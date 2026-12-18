"""End-to-end checks for a whole-pipeline analysis run.

The runs here are real: preprocessing, registration and deviation detection all execute
against the bundled synthetic pair, so the assertions are relationships between measured
values rather than hard-coded numbers.

Firebase is a different matter. There are no credentials in a test environment, so the
publishing tests substitute an in-memory stand-in for the Firestore client and check what
would be written to it: the document paths, the lifecycle of one run, and that a failed
run leaves the previous successful run's figures alone. They prove the shape of what this
code sends, not that a real Firestore accepted it; only a run against a real project or
the emulator can show that.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api import pointcloud  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analysis_runs, firebase_sync  # noqa: E402
from app.services import dataset_storage as storage  # noqa: E402
from app.services import deviation_detection, preprocessing, registration  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (preprocessing.available() and registration.available("gravity") and deviation_detection.available()),
    reason="The processing modules are not installed, so no real run can be made",
)


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("SITETWIN_DATA_DIR", str(tmp_path))
    return TestClient(app)


def _with_clouds(client: TestClient, dataset_id: str) -> None:
    assert client.post(f"/api/pointcloud/{dataset_id}/inputs/sample").status_code == 201


def _run(client: TestClient, dataset_id: str, **payload: Any) -> dict[str, Any]:
    response = client.post(f"/api/pointcloud/{dataset_id}/analysis", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


# --- the run itself -----------------------------------------------------------------


def test_analysis_is_absent_until_it_runs(client: TestClient) -> None:
    assert client.get("/api/pointcloud/never-run/analysis").status_code == 404


def test_a_run_executes_all_three_stages_in_order(client: TestClient) -> None:
    _with_clouds(client, "whole")
    result = _run(client, "whole", projectId="st-whole")

    assert result["status"] == "completed"
    assert result["failedStage"] is None and result["error"] is None
    assert [stage["stage"] for stage in result["stages"]] == list(analysis_runs.STAGE_ORDER)
    assert all(stage["status"] == "completed" for stage in result["stages"])
    # Each stage reports its own measured time, and the run's total is their sum.
    assert result["totalSeconds"] == pytest.approx(
        sum(stage["seconds"] for stage in result["stages"]), rel=0.02
    )
    # Every stage's own result is carried through unchanged.
    assert result["preprocessing"]["status"] == "completed"
    assert result["registration"]["status"] == "completed"
    assert result["deviation"]["status"] == "completed"
    assert result["projectId"] == "st-whole"


def test_metrics_only_restate_what_the_modules_measured(client: TestClient) -> None:
    """Every headline figure has to be traceable to the stage result beside it."""
    _with_clouds(client, "figures")
    result = _run(client, "figures")

    metrics = result["metrics"]
    summary = result["deviation"]["summary"]
    after = result["registration"]["after"]

    assert metrics["toleranceM"] == summary["thresholdM"]
    assert metrics["withinTolerancePercent"] == summary["withinTolerancePercent"]
    assert metrics["deviatingRegions"] == summary["deviatingRegions"]
    assert metrics["scanPointsAnalyzed"] == summary["scanPointsAnalyzed"]
    assert metrics["designPoints"] == summary["designPoints"]
    assert metrics["pointsCompared"] == summary["scanPointsAnalyzed"] + summary["designPoints"]
    assert metrics["meanDeviationMm"] == pytest.approx(summary["meanAbsDeviationM"] * 1000)
    assert metrics["p95DeviationMm"] == pytest.approx(summary["p95AbsDeviationM"] * 1000)
    assert metrics["registrationMethod"] == result["registration"]["method"]
    assert metrics["registrationFitnessAfter"] == after["fitness"]
    assert metrics["registrationImproved"] == result["registration"]["verdict"]["improved"]
    if after["inlierRmse"] is None:
        assert metrics["registrationRmseMm"] is None
    else:
        assert metrics["registrationRmseMm"] == pytest.approx(after["inlierRmse"] * 1000)


def test_the_largest_deviation_comes_only_from_structural_regions(client: TestClient) -> None:
    """Furniture and unobserved surfaces must not set the project's maximum deviation."""
    _with_clouds(client, "largest")
    result = _run(client, "largest")

    structural = [
        region["maxAbsDeviationM"] * 1000
        for region in result["deviation"]["regions"]
        if region["type"] in analysis_runs.STRUCTURAL_REGION_TYPES
    ]
    if structural:
        assert result["metrics"]["maxDeviationMm"] == pytest.approx(max(structural))
    else:
        # The largest of nothing is not zero, and must not be reported as a figure.
        assert result["metrics"]["maxDeviationMm"] is None


def test_the_run_is_read_back_exactly_as_it_was_stored(client: TestClient) -> None:
    _with_clouds(client, "reopen")
    result = _run(client, "reopen")

    stored = client.get("/api/pointcloud/reopen/analysis")
    assert stored.status_code == 200
    assert stored.json() == result


def test_artifacts_are_referenced_by_name_and_left_on_disk(client: TestClient) -> None:
    """Large files stay in the workspace; a run document carries only a reference."""
    _with_clouds(client, "files")
    result = _run(client, "files")

    names = {artifact["name"] for artifact in result["artifacts"]}
    assert {"alignedCloud", "transformation", "report", "clusters"} <= names
    for artifact in result["artifacts"]:
        path = storage.output_file("files", artifact["filename"])
        assert path is not None and path.is_file()
        assert artifact["sizeBytes"] == path.stat().st_size
        # A reference, never the bytes themselves.
        assert set(artifact) == {"name", "filename", "sizeBytes", "stage"}


# --- preconditions and failures -------------------------------------------------------


def test_an_analysis_without_stored_clouds_is_refused_and_recorded_nowhere(client: TestClient) -> None:
    response = client.post("/api/pointcloud/no-clouds/analysis", json={})
    assert response.status_code == 409
    assert "Missing stored input" in response.json()["detail"]
    # A precondition failure is not a failed analysis: there is no run to show.
    assert client.get("/api/pointcloud/no-clouds/analysis").status_code == 404


def test_an_unreadable_upload_is_refused_and_recorded_nowhere(client: TestClient) -> None:
    for kind in ("design", "as-built"):
        client.post(
            f"/api/pointcloud/broken/inputs/{kind}",
            files={"file": (f"{kind}.ply", b"not a point cloud at all", "application/octet-stream")},
        )
    response = client.post("/api/pointcloud/broken/analysis", json={})
    assert response.status_code == 409
    assert "could not be decoded" in response.json()["detail"]
    assert client.get("/api/pointcloud/broken/analysis").status_code == 404


def test_a_stage_that_raises_is_recorded_as_a_failed_run_with_no_figures(
    client: TestClient, monkeypatch
) -> None:
    _with_clouds(client, "breaks")

    def explode(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("the aligned cloud contains no points")

    monkeypatch.setattr(registration, "run", explode)
    result = _run(client, "breaks")

    assert result["status"] == "failed"
    assert result["failedStage"] == "registration"
    assert "the aligned cloud contains no points" in result["error"]
    assert result["metrics"] is None
    # The stage that did finish keeps what it measured; the run as a whole is not a result.
    assert result["preprocessing"]["status"] == "completed"
    assert result["registration"] is None and result["deviation"] is None
    assert [stage["status"] for stage in result["stages"]] == ["completed", "failed"]
    assert client.get("/api/pointcloud/breaks/analysis").json()["status"] == "failed"


def test_a_second_analysis_is_refused_while_one_is_running(client: TestClient) -> None:
    _with_clouds(client, "busy")
    storage.record_analysis(
        "busy",
        analysis_runs.start_record("in-flight", "busy", "busy", analysis_runs.now()),
    )
    response = client.post("/api/pointcloud/busy/analysis", json={})
    assert response.status_code == 409
    assert "already running" in response.json()["detail"]


def test_an_abandoned_run_does_not_block_the_dataset_forever(client: TestClient) -> None:
    """A run whose process died must not leave the project unable to try again."""
    _with_clouds(client, "stale")
    long_ago = (
        datetime.now(timezone.utc) - timedelta(seconds=pointcloud.ANALYSIS_STALE_SECONDS + 60)
    ).isoformat(timespec="seconds")
    storage.record_analysis(
        "stale", analysis_runs.start_record("abandoned", "stale", "stale", long_ago)
    )
    assert _run(client, "stale")["status"] == "completed"


def test_a_run_without_a_session_is_not_published_to_firebase(client: TestClient) -> None:
    """The run still happens, and says why nothing was stored."""
    _with_clouds(client, "anonymous")
    result = _run(client, "anonymous")

    assert result["firebase"]["synced"] is False
    assert result["firebase"]["documentPath"] is None
    assert "Firebase" in result["firebase"]["reason"]


def test_a_stage_run_inside_an_analysis_does_not_claim_to_be_unpublished(client: TestClient) -> None:
    """A run publishes itself once; its stages report null, not "not signed in"."""
    _with_clouds(client, "once")
    result = _run(client, "once")

    assert result["registration"]["firebase"] is None
    assert result["deviation"]["firebase"] is None


# --- what would be written to Firestore ------------------------------------------------
# These use a stand-in for the Firestore client. They check the paths and the lifecycle,
# not that a real Firestore accepted the write.


class FakeDocument:
    def __init__(self, store: dict[str, dict[str, Any]], path: str) -> None:
        self._store = store
        self.path = path
        self.id = path.rsplit("/", 1)[-1]

    def set(self, data: dict[str, Any], merge: bool = False) -> None:
        if merge:
            self._store.setdefault(self.path, {}).update(data)
        else:
            self._store[self.path] = dict(data)

    def collection(self, name: str) -> "FakeCollection":
        return FakeCollection(self._store, f"{self.path}/{name}")


class FakeCollection:
    def __init__(self, store: dict[str, dict[str, Any]], path: str) -> None:
        self._store = store
        self.path = path

    def document(self, doc_id: str | None = None) -> FakeDocument:
        return FakeDocument(self._store, f"{self.path}/{doc_id or 'auto'}")


class FakeClient:
    def __init__(self, store: dict[str, dict[str, Any]]) -> None:
        self._store = store

    def collection(self, name: str) -> FakeCollection:
        return FakeCollection(self._store, name)


@pytest.fixture
def firestore_documents(monkeypatch) -> dict[str, dict[str, Any]]:
    """Capture what would be written, under the paths it would be written to."""
    store: dict[str, dict[str, Any]] = {}
    import firebase_admin.firestore as admin_firestore

    import app.firebase_admin_config as config

    monkeypatch.setattr(config, "get_firebase_app", lambda: object())
    monkeypatch.setattr(admin_firestore, "client", lambda app=None: FakeClient(store))
    # No bucket is configured, so artifacts stay on disk and the run says so.
    monkeypatch.delenv("FIREBASE_STORAGE_BUCKET", raising=False)
    return store


@pytest.fixture
def signed_in(monkeypatch) -> str:
    """Answer every request as one signed-in Firebase user."""
    monkeypatch.setattr(pointcloud, "session_user_id", lambda _authorization: "firebase:uid-1")
    return "uid-1"


def test_a_completed_run_is_stored_under_the_user_and_project(
    client: TestClient, firestore_documents, signed_in
) -> None:
    _with_clouds(client, "published")
    result = _run(client, "published", projectId="st-published")

    run_id = result["runId"]
    run_path = f"users/uid-1/projects/st-published/runs/{run_id}"
    assert result["firebase"]["synced"] is True
    assert result["firebase"]["documentPath"] == run_path

    document = firestore_documents[run_path]
    assert document["stage"] == "analysis"
    assert document["status"] == "completed"
    assert document["projectId"] == "st-published"
    assert document["datasetId"] == "published"
    assert document["isDemo"] is False
    assert document["metrics"] == result["metrics"]
    # The regions and the parameters they were measured with travel; the clouds and the
    # per-cloud preprocessing tables do not.
    assert document["regions"] == result["deviation"]["regions"]
    assert document["parameters"] == result["deviation"]["parameters"]
    assert "preprocessing" not in document
    # Firestore refuses an array inside an array, so the 4x4 matrix is left to its file.
    assert "transformation" not in document["registration"]
    assert document["registration"]["movement"] == result["registration"]["movement"]
    # The files are referenced, and nothing was uploaded because no bucket is configured.
    assert [item["filename"] for item in document["references"]] == [
        item["filename"] for item in result["artifacts"]
    ]
    assert document["artifacts"] == []
    assert "FIREBASE_STORAGE_BUCKET" in (result["firebase"]["reason"] or "")

    # The project document the dashboard lists carries this run's own figures.
    project = firestore_documents["users/uid-1/projects/st-published"]
    assert project["status"] == "Completed"
    assert project["lastAnalysisId"] == run_id
    assert project["lastAnalysisStatus"] == "completed"
    assert project["conformance"] == result["metrics"]["withinTolerancePercent"]
    assert project["deviations"] == result["metrics"]["deviatingRegions"]
    assert project["points"] == result["metrics"]["pointsCompared"]
    assert project["analysisIsDemo"] is False


def test_a_run_is_announced_as_running_before_it_finishes(
    client: TestClient, firestore_documents, signed_in
) -> None:
    """The document exists while the run is in flight, so a page can see it."""
    started = firebase_sync.start_analysis(
        user_id="firebase:uid-1",
        project_id="st-live",
        dataset_id="live",
        run_id="run-live",
        started_at="2026-12-18T10:00:00+00:00",
    )
    assert started["synced"] is True

    document = firestore_documents["users/uid-1/projects/st-live/runs/run-live"]
    assert document["status"] == "running"
    assert document["completedAt"] is None
    assert "metrics" not in document
    assert firestore_documents["users/uid-1/projects/st-live"]["lastAnalysisStatus"] == "running"


def test_a_failed_run_does_not_overwrite_the_last_successful_one(
    client: TestClient, firestore_documents, signed_in, monkeypatch
) -> None:
    _with_clouds(client, "twice")
    good = _run(client, "twice", projectId="st-twice")
    assert good["status"] == "completed"
    measured = dict(firestore_documents["users/uid-1/projects/st-twice"])

    def explode(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("deviation detection ran out of memory")

    monkeypatch.setattr(deviation_detection, "run", explode)
    bad = _run(client, "twice", projectId="st-twice")
    assert bad["status"] == "failed" and bad["metrics"] is None
    assert bad["runId"] != good["runId"]

    # The failed run is its own document; the successful one is untouched.
    assert firestore_documents[f"users/uid-1/projects/st-twice/runs/{good['runId']}"]["status"] == "completed"
    assert firestore_documents[f"users/uid-1/projects/st-twice/runs/{bad['runId']}"]["status"] == "failed"

    project = firestore_documents["users/uid-1/projects/st-twice"]
    assert project["status"] == measured["status"] == "Completed"
    assert project["conformance"] == measured["conformance"]
    assert project["deviations"] == measured["deviations"]
    assert project["points"] == measured["points"]
    # It does record that the latest attempt failed, and why.
    assert project["lastAnalysisStatus"] == "failed"
    assert project["lastAnalysisId"] == bad["runId"]
    assert "ran out of memory" in project["lastAnalysisError"]


def test_a_run_with_more_regions_than_one_document_holds_is_trimmed_and_says_so(
    firestore_documents, signed_in
) -> None:
    regions = [
        {
            "id": index,
            "type": "extra_or_displaced",
            "severity": "minor",
            "points": 200,
            "centroid": [0.0, 0.0, 0.0],
            "sizeXyzM": [0.1, 0.1, 0.1],
            "meanDeviationM": 0.06,
            "maxAbsDeviationM": 0.07,
            "description": f"region {index}",
        }
        for index in range(firebase_sync.MAX_STORED_REGIONS + 25)
    ]
    status = firebase_sync.finish_analysis(
        user_id="firebase:uid-1",
        project_id="st-many",
        dataset_id="many",
        run_id="run-many",
        record={
            "runId": "run-many",
            "status": "completed",
            "completedAt": "2026-12-18T10:05:00+00:00",
            "metrics": None,
            "deviation": {"regions": regions, "parameters": {"thresholdM": 0.05}},
            "artifacts": [],
        },
    )
    assert status["synced"] is True

    document = firestore_documents["users/uid-1/projects/st-many/runs/run-many"]
    assert len(document["regions"]) == firebase_sync.MAX_STORED_REGIONS
    assert document["regionsTruncated"] is True


def test_nothing_published_nests_an_array_inside_an_array(
    client: TestClient, firestore_documents, signed_in
) -> None:
    """Firestore refuses it, and the client library only finds out at the server."""

    def nested(value: Any) -> bool:
        if isinstance(value, dict):
            return any(nested(item) for item in value.values())
        if isinstance(value, list):
            return any(isinstance(item, list) for item in value) or any(nested(item) for item in value)
        return False

    _with_clouds(client, "nested")
    result = _run(client, "nested", projectId="st-nested")
    assert result["status"] == "completed"
    # The run itself still reports the matrix over HTTP; only the document leaves it out.
    assert len(result["registration"]["transformation"]) == 4

    for path, document in firestore_documents.items():
        assert not nested(document), f"{path} nests an array inside an array"


def test_a_registration_stage_run_also_leaves_its_matrix_to_its_file(
    client: TestClient, firestore_documents, signed_in
) -> None:
    client.post("/api/pointcloud/stage-only/inputs/sample")
    client.post("/api/pointcloud/stage-only/preprocessing", json={})
    result = client.post(
        "/api/pointcloud/stage-only/registration", json={"projectId": "st-stage"}
    ).json()

    assert result["firebase"]["synced"] is True
    document = firestore_documents[result["firebase"]["documentPath"]]
    assert "transformation" not in document
    assert document["movement"] == result["movement"]


def test_publishing_failures_never_fail_the_run(client: TestClient, monkeypatch, signed_in) -> None:
    """Measuring is not optional; publishing is."""
    import app.firebase_admin_config as config

    def unreachable() -> None:
        raise RuntimeError("Firestore is unreachable from this machine")

    monkeypatch.setattr(config, "get_firebase_app", unreachable)
    _with_clouds(client, "offline")
    result = _run(client, "offline", projectId="st-offline")

    assert result["status"] == "completed"
    assert result["metrics"] is not None
    assert result["firebase"]["synced"] is False
    assert "unreachable" in result["firebase"]["reason"]
