"""The deviation heatmap, the per-run archive and the PDF report.

These run the real modules on the bundled synthetic pair. They check that the heatmap is
the Student 3 module's own (its colour scale, its sample of points), that a run's files are
kept under its own id and survive later runs and "Clear dataset", that a report is built
from that run's archive and never overwrites an earlier one, and that a run recorded before
archiving is adopted only when the files on disk still reproduce it.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app  # noqa: E402
from app.services import dataset_storage as storage  # noqa: E402
from app.services import deviation_detection, preprocessing, run_archive  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (preprocessing.available() and deviation_detection.available()),
    reason="Open3D preprocessing or the deviation module is not installed",
)


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("SITETWIN_DATA_DIR", str(tmp_path))
    return TestClient(app)


def _deviation(client: TestClient, dataset_id: str, **options) -> dict:
    client.post(f"/api/pointcloud/{dataset_id}/inputs/sample")
    assert client.post(f"/api/pointcloud/{dataset_id}/preprocessing", json={}).status_code == 200
    assert client.post(f"/api/pointcloud/{dataset_id}/registration", json={}).status_code == 200
    response = client.post(f"/api/pointcloud/{dataset_id}/deviation", json={"projectId": dataset_id, **options})
    assert response.status_code == 200
    return response.json()


def _read_ply(data: bytes) -> tuple[list[str], np.ndarray]:
    header, _, body = data.partition(b"end_header\n")
    lines = header.decode("ascii").splitlines()
    count = int(next(line for line in lines if line.startswith("element vertex")).split()[-1])
    dtype = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("red", "u1"), ("green", "u1"), ("blue", "u1"), ("deviation", "<f4")])
    return lines, np.frombuffer(body, dtype=dtype, count=count)


def test_heatmap_colours_are_the_plotly_turbo_scale() -> None:
    module = deviation_detection._module()
    from plotly.colors import get_colorscale

    stops = get_colorscale("Turbo")
    # At every stop the colour is exactly the stop's colour; beyond vmax it is the last one.
    positions = np.array([t for t, _ in stops]) * 0.30
    rgb = module.heatmap_colors(positions, vmax=0.30)
    expected = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in stops]
    assert rgb.tolist() == expected
    assert module.heatmap_colors(np.array([5.0, np.nan]), vmax=0.30).tolist() == [expected[-1], expected[0]]


def test_a_deviation_run_keeps_its_heatmap_under_its_own_id(client: TestClient) -> None:
    result = _deviation(client, "heat")
    run_id = result["runId"]
    assert run_id and result["heatmapCloudFile"] and result["heatmapImageFile"]
    assert result["heatmap"]["colorscale"] == "Turbo"
    assert result["heatmap"]["vmaxM"] == pytest.approx(0.30)

    run = client.get(f"/api/pointcloud/heat/runs/{run_id}").json()
    assert run["kind"] == "deviation" and run["adopted"] is False
    assert run["summary"] == result["summary"]
    assert all(run["files"][role] for role in ("report", "clusters", "heatmap", "heatmapCloud", "heatmapImage"))

    cloud = client.get(f"/api/pointcloud/heat/runs/{run_id}/files/heatmapCloud")
    assert cloud.status_code == 200
    header, vertices = _read_ply(cloud.content)
    assert "property float deviation" in header
    # The module's seeded sample of the points it compared, coloured by its own scale.
    assert len(vertices) == min(120000, result["summary"]["scanPointsAnalyzed"])
    assert len(vertices) == result["heatmap"]["cloudPoints"]
    module = deviation_detection._module()
    recoloured = module.heatmap_colors(np.abs(vertices["deviation"]), vmax=0.30)
    assert (recoloured == np.stack([vertices["red"], vertices["green"], vertices["blue"]], axis=1)).all()

    image = client.get(f"/api/pointcloud/heat/runs/{run_id}/files/heatmapImage")
    assert image.status_code == 200 and image.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_a_later_run_does_not_replace_an_earlier_runs_files(client: TestClient) -> None:
    first = _deviation(client, "two-runs", threshold=0.05)
    second = client.post("/api/pointcloud/two-runs/deviation", json={"projectId": "two-runs", "threshold": 0.10}).json()
    assert first["runId"] != second["runId"]

    earlier = client.get(f"/api/pointcloud/two-runs/runs/{first['runId']}").json()
    later = client.get(f"/api/pointcloud/two-runs/runs/{second['runId']}").json()
    assert earlier["summary"]["thresholdM"] == pytest.approx(0.05)
    assert later["summary"]["thresholdM"] == pytest.approx(0.10)
    assert earlier["summary"] == first["summary"]
    listing = client.get("/api/pointcloud/two-runs/runs").json()
    assert {item["runId"] for item in listing} == {first["runId"], second["runId"]}


def test_a_report_is_generated_from_the_run_and_never_overwritten(client: TestClient) -> None:
    result = _deviation(client, "report-run")
    run_id = result["runId"]
    project = {"project": {"id": "report-run", "name": "07", "client": "Test client"}}

    first = client.post(f"/api/pointcloud/report-run/runs/{run_id}/reports", json=project)
    second = client.post(f"/api/pointcloud/report-run/runs/{run_id}/reports", json=project)
    assert first.status_code == second.status_code == 201
    assert first.json()["reportId"] != second.json()["reportId"]

    pdf = client.get(f"/api/pointcloud/report-run/runs/{run_id}/reports/{first.json()['reportId']}")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert len(client.get(f"/api/pointcloud/report-run/runs/{run_id}").json()["reports"]) == 2


def test_report_text_carries_this_runs_figures(client: TestClient) -> None:
    result = _deviation(client, "report-text")
    record = run_archive.read("report-text", result["runId"])
    from app.services.reporting.context import build_context

    ctx = build_context(record, {"id": "report-text", "name": "07"}, report_id="report-x", generated_at="2026-12-25T00:00:00+00:00")
    summary = result["summary"]
    assert ctx.counts["withinPercent"] == summary["withinTolerancePercent"]
    assert ctx.counts["deviatingRegions"] == summary["deviatingRegions"]
    assert ctx.counts["withinPoints"] + ctx.counts["outsidePoints"] == summary["scanPointsAnalyzed"]
    assert f"{summary['withinTolerancePercent']:.1f}%" in ctx.findings[0]
    assert [stage["name"] for stage in ctx.stages] == [
        "Data input", "Preprocessing", "Registration", "Deviation detection", "Clustering", "Final results",
    ]
    assert ctx.project_label == "Project 07"


def test_clearing_the_dataset_keeps_the_archived_runs(client: TestClient) -> None:
    result = _deviation(client, "keep")
    assert client.delete("/api/pointcloud/keep").status_code == 200
    assert client.get(f"/api/pointcloud/keep/runs/{result['runId']}").status_code == 200


def test_an_unarchived_run_is_adopted_only_when_its_files_reproduce_it(client: TestClient) -> None:
    result = _deviation(client, "legacy")
    # Make the dataset look like one recorded before archiving: no run id, no heatmap extras.
    shutil.rmtree(run_archive.run_dir("legacy", result["runId"]))
    meta = storage.read_metadata("legacy")
    for key in ("runId", "heatmapCloudFile", "heatmapImageFile", "heatmap"):
        meta["deviation"].pop(key, None)
    storage.write_metadata("legacy", meta)
    completed_at = meta["deviation"]["completedAt"]

    # A different completion time is a different run: refused, nothing archived.
    other = client.get("/api/pointcloud/legacy/runs/FirestoreDocId1", params={"completedAt": "2020-01-01T00:00:00+00:00"})
    assert other.status_code == 404
    assert run_archive.read("legacy", "FirestoreDocId1") is None

    adopted = client.get("/api/pointcloud/legacy/runs/FirestoreDocId1", params={"completedAt": completed_at})
    assert adopted.status_code == 200
    body = adopted.json()
    assert body["adopted"] is True and body["reproduction"] is None
    assert body["summary"] == result["summary"]
    assert body["files"]["heatmapCloud"] and body["files"]["heatmapImage"]
    assert body["heatmap"]["colorscale"] == "Turbo"


def test_a_tampered_record_is_not_given_a_heatmap(client: TestClient) -> None:
    _deviation(client, "tampered")
    meta = storage.read_metadata("tampered")
    for key in ("runId", "heatmapCloudFile", "heatmapImageFile"):
        meta["deviation"].pop(key, None)
    meta["deviation"]["summary"]["withinTolerancePercent"] += 1.0  # no longer what the files measure
    storage.write_metadata("tampered", meta)

    body = client.get("/api/pointcloud/tampered/runs/OldDoc", params={"completedAt": meta["deviation"]["completedAt"]}).json()
    assert body["files"]["heatmapCloud"] is None
    assert body["files"]["heatmapImage"] is None
    assert "no longer reproduce" in body["reproduction"]


def test_run_and_report_ids_are_validated(client: TestClient) -> None:
    assert client.get("/api/pointcloud/any/runs/bad.id").status_code == 422
    assert client.get("/api/pointcloud/any/runs/ok-id/reports/not-a-report").status_code == 404
    assert client.post("/api/pointcloud/any/runs/never/reports", json={}).status_code == 404
