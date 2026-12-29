"""Keep each completed measurement run's files, so a later run cannot overwrite them.

Every stage writes into the dataset's single ``output`` folder, under fixed names: the
next deviation run replaces ``deviation_heatmap.html`` and the rest. That is right for
the workspace, which shows the current state of the dataset, and wrong for history: a
report must describe the run it was made from, not whatever ran last.

So when a deviation run or a whole-pipeline analysis completes, its files are copied
here under the run's own id, together with ``run.json``: the measurements and the
registration and preprocessing records the run was measured on. Reports are generated
from that folder and saved beside it, one file per generation, so regenerating a report
never replaces an earlier one.

The archive lives outside the dataset folder on purpose. "Clear dataset" removes the
dataset folder to start the workspace over; it does not erase the history of runs that
were already measured and published. Deleting the whole project does: see ``delete_dataset``.

The run id is also the run's Firestore document id, so a record read from Firestore
names the folder its files are in.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services import dataset_storage as storage

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
REPORT_ID_PATTERN = re.compile(r"^report-[0-9TZ-]{15,40}$")
SNAPSHOT = "run.json"
REPORTS_DIR = "reports"

#: The files a run keeps, by role, and the name each is stored under in its folder.
FILE_NAMES = {
    "report": "deviation_report.json",
    "clusters": "deviation_clusters.csv",
    "heatmap": "deviation_heatmap.html",
    "heatmapCloud": "deviation_heatmap_cloud.ply",
    "heatmapImage": "deviation_heatmap.png",
}


class ArchiveError(ValueError):
    """The request cannot be mapped onto a run folder."""


def archive_root() -> Path:
    override = os.getenv("SITETWIN_DATA_DIR")
    base = Path(override).expanduser() if override else Path(__file__).resolve().parents[2] / "data"
    return base / "runs"


def safe_run_id(run_id: str) -> str:
    if not RUN_ID_PATTERN.match(run_id):
        raise ArchiveError("Run id must be 1-64 letters, digits, dash or underscore.")
    return run_id


def run_dir(dataset_id: str, run_id: str) -> Path:
    return archive_root() / storage.safe_id(dataset_id) / safe_run_id(run_id)


def delete_dataset(dataset_id: str) -> None:
    """Remove every archived run and report of a deleted project. Raises if a file remains."""
    path = archive_root() / storage.safe_id(dataset_id)
    if path.exists():
        shutil.rmtree(path)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def archive(dataset_id: str, run_id: str, snapshot: dict[str, Any], files: dict[str, Path | None]) -> dict[str, Any]:
    """Copy one run's files into its own folder and write its snapshot.

    ``files`` maps a role in :data:`FILE_NAMES` to the file the run wrote; a role whose
    file was not written (a heatmap that failed to render) is recorded as absent rather
    than filled from another run.
    """
    target = run_dir(dataset_id, run_id)
    if (target / SNAPSHOT).is_file():
        # A run id names one run; it is never re-archived with different files.
        return read(dataset_id, run_id) or {}
    target.mkdir(parents=True, exist_ok=True)
    stored: dict[str, str | None] = {}
    for role, name in FILE_NAMES.items():
        source = files.get(role)
        if source is not None and Path(source).is_file():
            shutil.copy2(source, target / name)
            stored[role] = name
        else:
            stored[role] = None
    record = {**snapshot, "runId": run_id, "datasetId": dataset_id, "files": stored, "archivedAt": _now()}
    (target / SNAPSHOT).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


def read(dataset_id: str, run_id: str) -> dict[str, Any] | None:
    path = run_dir(dataset_id, run_id) / SNAPSHOT
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def file(dataset_id: str, run_id: str, role: str) -> Path | None:
    record = read(dataset_id, run_id)
    name = (record or {}).get("files", {}).get(role)
    if not name:
        return None
    path = run_dir(dataset_id, run_id) / Path(name).name
    return path if path.is_file() else None


def add_files(dataset_id: str, run_id: str, files: dict[str, Path]) -> dict[str, Any]:
    """Add files produced later for the same run (a heatmap reproduced from its inputs)."""
    record = read(dataset_id, run_id)
    if record is None:
        raise ArchiveError("No archived run with that id.")
    target = run_dir(dataset_id, run_id)
    for role, source in files.items():
        if role in FILE_NAMES and Path(source).is_file() and not record["files"].get(role):
            shutil.copy2(source, target / FILE_NAMES[role])
            record["files"][role] = FILE_NAMES[role]
    (target / SNAPSHOT).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return record


# --- Reports ------------------------------------------------------------------------


def reports_dir(dataset_id: str, run_id: str) -> Path:
    return run_dir(dataset_id, run_id) / REPORTS_DIR


def new_report_path(dataset_id: str, run_id: str) -> tuple[str, Path]:
    """A fresh file for a new report. Earlier reports are never overwritten."""
    folder = reports_dir(dataset_id, run_id)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    report_id = f"report-{stamp}"
    return report_id, folder / f"{report_id}.pdf"


def list_reports(dataset_id: str, run_id: str) -> list[dict[str, Any]]:
    folder = reports_dir(dataset_id, run_id)
    if not folder.is_dir():
        return []
    entries = []
    for path in sorted(folder.glob("report-*.pdf"), reverse=True):
        meta_path = path.with_suffix(".json")
        meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                meta = {}
        entries.append({
            "reportId": path.stem,
            "runId": run_id,
            "datasetId": dataset_id,
            "generatedAt": meta.get("generatedAt"),
            "sizeBytes": path.stat().st_size,
            "filename": path.name,
        })
    return entries


def report_file(dataset_id: str, run_id: str, report_id: str) -> Path | None:
    if not REPORT_ID_PATTERN.match(report_id):
        raise ArchiveError("Unknown report id.")
    path = reports_dir(dataset_id, run_id) / f"{report_id}.pdf"
    return path if path.is_file() else None


def list_runs(dataset_id: str) -> list[dict[str, Any]]:
    """Every archived run of a dataset with its saved reports, newest run first."""
    folder = archive_root() / storage.safe_id(dataset_id)
    if not folder.is_dir():
        return []
    runs = []
    for child in folder.iterdir():
        if not child.is_dir() or not RUN_ID_PATTERN.match(child.name):
            continue
        record = read(dataset_id, child.name)
        if record is None:
            continue
        runs.append({
            "runId": child.name,
            "kind": record.get("kind"),
            "projectId": record.get("projectId"),
            "completedAt": record.get("completedAt"),
            "files": record.get("files", {}),
            "reports": list_reports(dataset_id, child.name),
        })
    return sorted(runs, key=lambda item: item.get("completedAt") or "", reverse=True)
