"""End-to-end checks for the point-cloud dataset endpoints.

These run the real preprocessing module against the bundled synthetic pair, so they
assert relationships between measured values rather than hard-coded point counts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.services import dataset_storage as storage  # noqa: E402
from app.services import deviation_detection, preprocessing, registration  # noqa: E402

pytestmark = pytest.mark.skipif(
    not preprocessing.available(), reason="Open3D preprocessing module is not installed"
)


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("SITETWIN_DATA_DIR", str(tmp_path))
    return TestClient(app)


def test_unknown_dataset_is_empty_not_invented(client: TestClient) -> None:
    body = client.get("/api/pointcloud/fresh").json()
    assert body == {
        "datasetId": "fresh",
        "moduleAvailable": True,
        "registrationAvailable": registration.available(),
        "registrationMethods": registration.methods_available(),
        "deviationAvailable": deviation_detection.available(),
        "inputs": {"design": None, "asBuilt": None},
        "ready": False,
        "preprocessing": None,
        "registration": None,
        "deviation": None,
    }


def test_dataset_id_is_validated(client: TestClient) -> None:
    assert client.get("/api/pointcloud/bad!id").status_code == 400


def test_sample_pair_loads_with_measured_facts(client: TestClient) -> None:
    body = client.post("/api/pointcloud/sample-run/inputs/sample").json()
    assert body["ready"] is True
    for entry, name in ((body["inputs"]["design"], "design.ply"), (body["inputs"]["asBuilt"], "as_built.ply")):
        assert entry["valid"] is True
        assert entry["source"] == "sample"
        assert entry["filename"] == name
        assert entry["pointCount"] > 0
        assert entry["error"] is None
        assert len(entry["bounds"]["dimensions"]) == 3


def test_preprocessing_reports_real_reductions(client: TestClient) -> None:
    client.post("/api/pointcloud/reduce/inputs/sample")
    response = client.post(
        "/api/pointcloud/reduce/preprocessing",
        json={"voxelSize": 0.05, "nbNeighbors": 20, "stdRatio": 2.0},
    )
    assert response.status_code == 200
    result = response.json()

    assert result["status"] == "completed"
    assert result["alignment"] == "not performed"
    assert {item["kind"] for item in result["datasets"]} == {"design", "as-built"}
    for dataset in result["datasets"]:
        assert dataset["finalPoints"] <= dataset["downsampledPoints"] <= dataset["originalPoints"]
        assert dataset["outliersRemoved"] == dataset["downsampledPoints"] - dataset["finalPoints"]
        assert 0 <= dataset["outlierRemovalPercent"] <= 100
        assert dataset["totalReductionPercent"] == pytest.approx(
            100 * (dataset["originalPoints"] - dataset["finalPoints"]) / dataset["originalPoints"]
        )
        assert dataset["warnings"]

    # The stored result is served back unchanged.
    assert client.get("/api/pointcloud/reduce/preprocessing").json() == result


def test_clouds_are_served_for_every_stage(client: TestClient) -> None:
    client.post("/api/pointcloud/served/inputs/sample")
    client.post("/api/pointcloud/served/preprocessing", json={})
    for stage in ("input", "downsampled", "processed"):
        for kind in ("design", "as-built"):
            response = client.get(f"/api/pointcloud/served/clouds/{kind}", params={"stage": stage})
            assert response.status_code == 200
            assert response.content[:3] == b"ply"


def test_voxel_only_cloud_matches_the_reported_count(client: TestClient) -> None:
    """The intermediate cloud is a re-run of the pipeline's own voxel stage."""
    client.post("/api/pointcloud/voxel/inputs/sample")
    result = client.post("/api/pointcloud/voxel/preprocessing", json={"voxelSize": 0.05}).json()

    for dataset in result["datasets"]:
        assert dataset["downsampledFile"], "the voxel-only cloud should have been written"
        served = client.get(
            f"/api/pointcloud/voxel/clouds/{dataset['kind']}", params={"stage": "downsampled"}
        )
        # The byte stream is the stage the number beside it describes.
        assert served.headers["X-Point-Count"] == str(dataset["downsampledPoints"])
        assert dataset["downsampledPoints"] > dataset["finalPoints"]


def test_voxel_stage_is_discarded_when_it_contradicts_the_run(tmp_path) -> None:
    """A mismatch must leave the stage unavailable instead of drawable."""
    summary = {
        "parameters": {"voxelSize": 0.05},
        "datasets": [
            {
                "kind": "design",
                "sourceUnit": "m",
                "outputUnit": "m",
                # Deliberately wrong, so the written cloud cannot agree with it.
                "downsampledPoints": 1,
            }
        ],
    }
    attached = preprocessing.attach_voxel_stage(
        summary, {"design": preprocessing.sample_path("design")}, tmp_path
    )
    assert attached["datasets"][0]["downsampledFile"] is None
    assert not (tmp_path / preprocessing.DOWNSAMPLED_FILENAMES["design"]).exists()


def test_processed_stage_needs_a_run_first(client: TestClient) -> None:
    client.post("/api/pointcloud/unrun/inputs/sample")
    response = client.get("/api/pointcloud/unrun/clouds/design", params={"stage": "processed"})
    assert response.status_code == 404


def test_preprocessing_without_inputs_is_refused(client: TestClient) -> None:
    response = client.post("/api/pointcloud/nothing/preprocessing", json={})
    assert response.status_code == 409
    assert "design" in response.json()["detail"]


def test_unsupported_upload_format_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/pointcloud/formats/inputs/design",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 415


def test_unreadable_upload_is_reported_without_the_server_path(client: TestClient) -> None:
    body = client.post(
        "/api/pointcloud/broken/inputs/design",
        files={"file": ("broken.ply", b"not a point cloud", "application/octet-stream")},
    ).json()

    entry = body["inputs"]["design"]
    assert entry["valid"] is False
    assert entry["error"].startswith("broken.ply:")
    assert "pointcloud" not in entry["error"]
    assert body["ready"] is False


def test_empty_upload_is_refused_as_unprocessable_not_oversized(client: TestClient) -> None:
    response = client.post(
        "/api/pointcloud/hollow/inputs/design",
        files={"file": ("empty.ply", b"", "application/octet-stream")},
    )
    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()
    # Nothing was recorded, so the dataset is still waiting for a design cloud.
    assert client.get("/api/pointcloud/hollow").json()["inputs"]["design"] is None


def test_upload_above_the_configured_limit_is_refused(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("SITETWIN_MAX_UPLOAD_BYTES", "1024")
    response = client.post(
        "/api/pointcloud/toobig/inputs/as-built",
        files={"file": ("big.ply", b"x" * 4096, "application/octet-stream")},
    )
    assert response.status_code == 413
    assert client.get("/api/pointcloud/toobig").json()["inputs"]["asBuilt"] is None
    # The rejected bytes are not left behind on disk.
    assert storage.input_file("toobig", "as-built") is None


def test_uploading_both_clouds_makes_the_dataset_ready_for_the_pipeline(client: TestClient) -> None:
    """What the New Project form does: upload a pair, then run the pipeline on it."""
    for kind, name in (("design", "design"), ("as-built", "as_built")):
        source = preprocessing.sample_path(kind)
        with source.open("rb") as handle:
            body = client.post(
                f"/api/pointcloud/from-form/inputs/{kind}",
                files={"file": (f"{name}_upload.ply", handle.read(), "application/octet-stream")},
            ).json()

    entry = body["inputs"]["asBuilt"]
    assert entry["source"] == "upload"
    assert entry["filename"] == "as_built_upload.ply"
    assert entry["valid"] is True
    assert entry["pointCount"] > 0
    assert body["ready"] is True
    # The same dataset the form uploaded into is the one the pipeline reads.
    assert client.post("/api/pointcloud/from-form/preprocessing", json={}).status_code == 200


def test_replacing_an_input_drops_the_stale_result(client: TestClient) -> None:
    client.post("/api/pointcloud/stale/inputs/sample")
    client.post("/api/pointcloud/stale/preprocessing", json={})
    assert client.get("/api/pointcloud/stale").json()["preprocessing"] is not None

    design = preprocessing.sample_path("design")
    with design.open("rb") as handle:
        client.post(
            "/api/pointcloud/stale/inputs/design",
            files={"file": ("other.ply", handle.read(), "application/octet-stream")},
        )
    assert client.get("/api/pointcloud/stale").json()["preprocessing"] is None


def test_clearing_removes_everything(client: TestClient) -> None:
    client.post("/api/pointcloud/wipe/inputs/sample")
    body = client.delete("/api/pointcloud/wipe").json()
    assert body["inputs"] == {"design": None, "asBuilt": None}
    assert body["ready"] is False


# --- Stage 3 and Stage 4 ------------------------------------------------------------
# These run the real modules against the bundled synthetic pair, so they assert
# relationships between measured values rather than hard-coded figures.

needs_registration = pytest.mark.skipif(
    not registration.available("gravity"), reason="Gravity-aware registration is not installed"
)
needs_deviation = pytest.mark.skipif(
    not deviation_detection.available(), reason="Deviation module is not installed"
)


def _prepared(client: TestClient, dataset_id: str) -> None:
    client.post(f"/api/pointcloud/{dataset_id}/inputs/sample")
    assert client.post(f"/api/pointcloud/{dataset_id}/preprocessing", json={}).status_code == 200


def test_registration_needs_preprocessing_first(client: TestClient) -> None:
    client.post("/api/pointcloud/unprepared/inputs/sample")
    response = client.post("/api/pointcloud/unprepared/registration", json={})
    assert response.status_code == 409
    assert "preprocessing" in response.json()["detail"].lower()


def test_registration_result_is_absent_until_it_runs(client: TestClient) -> None:
    assert client.get("/api/pointcloud/never-aligned/registration").status_code == 404


@needs_registration
def test_registration_reports_fitness_before_and_after(client: TestClient) -> None:
    """The verdict has to be derivable from the two figures beside it."""
    _prepared(client, "aligned")
    response = client.post("/api/pointcloud/aligned/registration", json={"method": "gravity"})
    assert response.status_code == 200
    result = response.json()

    assert result["status"] == "completed"
    assert result["method"] == "gravity"
    assert 0 <= result["before"]["fitness"] <= 1
    assert 0 <= result["after"]["fitness"] <= 1
    assert result["verdict"]["improved"] is (result["after"]["fitness"] >= result["before"]["fitness"])
    assert result["verdict"]["fitnessChange"] == pytest.approx(
        result["after"]["fitness"] - result["before"]["fitness"]
    )
    # Four yaw candidates, exactly one of them kept.
    assert len(result["steps"]) == 4
    assert sum(1 for step in result["steps"] if step["selected"]) == 1
    assert len(result["transformation"]) == 4
    assert result["transformation"][3] == [0, 0, 0, 1]

    # The stored result is served back unchanged.
    assert client.get("/api/pointcloud/aligned/registration").json() == result


@needs_registration
def test_gravity_registration_keeps_the_pair_aligned(client: TestClient) -> None:
    """The bundled pair is already in one frame, so alignment must not make it worse."""
    _prepared(client, "already")
    result = client.post("/api/pointcloud/already/registration", json={"method": "gravity"}).json()

    assert result["verdict"]["improved"] is True
    assert result["after"]["fitness"] > 0.5
    # Nothing to correct, so the transformation it chose barely moves the scan.
    assert result["movement"]["rotationDegrees"] < 1
    assert result["movement"]["translationMeters"] < 0.1


@needs_registration
def test_aligned_cloud_is_served_for_the_viewer(client: TestClient) -> None:
    _prepared(client, "serve-aligned")
    result = client.post("/api/pointcloud/serve-aligned/registration", json={}).json()

    for kind, points in (("as-built", result["source"]["points"]), ("design", result["target"]["points"])):
        response = client.get(f"/api/pointcloud/serve-aligned/clouds/{kind}", params={"stage": "aligned"})
        assert response.status_code == 200
        assert response.content[:3] == b"ply"
        assert response.headers["X-Point-Count"] == str(points)


def test_aligned_stage_needs_registration_first(client: TestClient) -> None:
    _prepared(client, "no-alignment")
    response = client.get("/api/pointcloud/no-alignment/clouds/as-built", params={"stage": "aligned"})
    assert response.status_code == 409


@needs_registration
def test_rerunning_preprocessing_drops_the_alignment(client: TestClient) -> None:
    _prepared(client, "stale-alignment")
    client.post("/api/pointcloud/stale-alignment/registration", json={})
    assert client.get("/api/pointcloud/stale-alignment").json()["registration"] is not None

    client.post("/api/pointcloud/stale-alignment/preprocessing", json={})
    assert client.get("/api/pointcloud/stale-alignment").json()["registration"] is None
    assert client.get("/api/pointcloud/stale-alignment/registration").status_code == 404


def test_deviation_needs_registration_first(client: TestClient) -> None:
    _prepared(client, "unaligned")
    response = client.post("/api/pointcloud/unaligned/deviation", json={})
    assert response.status_code == 409
    assert "registration" in response.json()["detail"].lower()


@needs_registration
@needs_deviation
def test_deviation_reports_measured_shares_that_add_up(client: TestClient) -> None:
    _prepared(client, "deviation")
    client.post("/api/pointcloud/deviation/registration", json={})
    response = client.post("/api/pointcloud/deviation/deviation", json={})
    assert response.status_code == 200
    result = response.json()
    summary = result["summary"]

    assert result["status"] == "completed"
    assert summary["scanPointsAnalyzed"] > 0
    # Every scan point is within tolerance, a structural deviation, or an object.
    assert (
        summary["withinTolerancePercent"]
        + summary["structuralDeviationPercent"]
        + summary["objectPointsPercent"]
    ) == pytest.approx(100, abs=1e-6)
    assert summary["medianAbsDeviationM"] <= summary["p95AbsDeviationM"]
    assert summary["thresholdM"] == result["parameters"]["thresholdM"]

    # Each region the module found is reported with its own measurement.
    for region in result["regions"]:
        assert region["points"] > 0
        assert len(region["centroid"]) == 3
        assert len(region["sizeXyzM"]) == 3
        assert region["maxAbsDeviationM"] >= abs(region["meanDeviationM"])
        assert region["description"]

    assert client.get("/api/pointcloud/deviation/deviation").json() == result


@needs_registration
@needs_deviation
def test_deviation_artifacts_are_served(client: TestClient) -> None:
    _prepared(client, "artifacts")
    client.post("/api/pointcloud/artifacts/registration", json={})
    result = client.post("/api/pointcloud/artifacts/deviation", json={}).json()

    clusters = client.get("/api/pointcloud/artifacts/deviation/clusters")
    assert clusters.status_code == 200
    assert clusters.text.splitlines()[0].startswith("\ufeffid,type,severity") or \
        clusters.text.splitlines()[0].lstrip("\ufeff").startswith("id,type,severity")

    if result["heatmapFile"]:
        heatmap = client.get("/api/pointcloud/artifacts/deviation/heatmap")
        assert heatmap.status_code == 200
        assert "<html" in heatmap.text[:2000].lower()


@needs_registration
@needs_deviation
def test_rerunning_registration_drops_the_deviation_result(client: TestClient) -> None:
    """A deviation result describes one alignment; a new alignment invalidates it."""
    _prepared(client, "stale-deviation")
    client.post("/api/pointcloud/stale-deviation/registration", json={})
    client.post("/api/pointcloud/stale-deviation/deviation", json={})
    assert client.get("/api/pointcloud/stale-deviation").json()["deviation"] is not None

    client.post("/api/pointcloud/stale-deviation/registration", json={})
    assert client.get("/api/pointcloud/stale-deviation").json()["deviation"] is None


@needs_registration
def test_a_run_without_a_session_is_not_published_to_firebase(client: TestClient) -> None:
    """The run still happens, and says why nothing was stored."""
    _prepared(client, "no-session")
    result = client.post("/api/pointcloud/no-session/registration", json={}).json()

    assert result["firebase"]["synced"] is False
    assert result["firebase"]["documentPath"] is None
    assert result["firebase"]["artifacts"] == []
    assert "Firebase" in result["firebase"]["reason"]


def test_unknown_registration_method_is_refused(client: TestClient) -> None:
    response = client.post("/api/pointcloud/bad-method/registration", json={"method": "magic"})
    assert response.status_code == 422


def test_a_negligible_fitness_change_is_not_called_worse() -> None:
    def scored(fitness: float) -> dict:
        return {"fitness": fitness, "inlierRmse": 0.02, "correspondences": 100}

    assert registration._verdict(scored(0.8018), scored(0.8017))["improved"] is True
    assert registration._verdict(scored(0.967), scored(0.955))["improved"] is False
