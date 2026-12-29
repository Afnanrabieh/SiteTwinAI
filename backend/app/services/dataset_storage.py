"""On-disk workspace for the point-cloud datasets a development session works on.

Uploaded and sampled clouds are written under ``backend/data/pointcloud`` so that
preprocessing and the 3D viewer read the same bytes. Client-supplied names are
never used as paths: a dataset identifier must match a strict pattern and the
stored filename is derived from the validated kind and suffix.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO, Literal

Kind = Literal["design", "as-built"]
KINDS: tuple[Kind, ...] = ("design", "as-built")
STORED_STEMS: dict[str, str] = {"design": "design", "as-built": "as_built"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
CHUNK_BYTES = 1024 * 1024


class StorageError(ValueError):
    """The request cannot be mapped onto a safe location on disk."""


def data_root() -> Path:
    override = os.getenv("SITETWIN_DATA_DIR")
    base = Path(override).expanduser() if override else Path(__file__).resolve().parents[2] / "data"
    return base / "pointcloud"


def safe_id(dataset_id: str) -> str:
    if not ID_PATTERN.match(dataset_id) or ".." in dataset_id:
        raise StorageError(
            "Dataset id must be 1-64 characters of letters, digits, dot, dash or underscore."
        )
    return dataset_id


def safe_kind(kind: str) -> Kind:
    if kind not in KINDS:
        raise StorageError(f"Unknown cloud kind {kind!r}; expected one of {list(KINDS)}.")
    return kind  # type: ignore[return-value]


def dataset_dir(dataset_id: str) -> Path:
    return data_root() / safe_id(dataset_id)


def input_dir(dataset_id: str) -> Path:
    return dataset_dir(dataset_id) / "input"


def output_dir(dataset_id: str) -> Path:
    return dataset_dir(dataset_id) / "output"


def view_dir(dataset_id: str) -> Path:
    return dataset_dir(dataset_id) / "view"


def _metadata_path(dataset_id: str) -> Path:
    return dataset_dir(dataset_id) / "dataset.json"


def empty_metadata() -> dict[str, Any]:
    return {
        "inputs": {},
        "preprocessing": None,
        "registration": None,
        "deviation": None,
        "analysis": None,
    }


def read_metadata(dataset_id: str) -> dict[str, Any]:
    path = _metadata_path(dataset_id)
    if not path.is_file():
        return empty_metadata()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_metadata()
    for key, default in empty_metadata().items():
        data.setdefault(key, default)
    return data


def write_metadata(dataset_id: str, data: dict[str, Any]) -> None:
    path = _metadata_path(dataset_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def display_name(filename: str | None) -> str:
    """A client filename is shown, never used to build a path."""
    cleaned = Path(filename or "").name.strip()
    return cleaned[:120] or "unnamed"


def stored_path(dataset_id: str, kind: str, suffix: str) -> Path:
    return input_dir(dataset_id) / f"{STORED_STEMS[safe_kind(kind)]}{suffix.lower()}"


def max_upload_bytes() -> int:
    try:
        return max(1, int(os.getenv("SITETWIN_MAX_UPLOAD_BYTES", str(512 * 1024 * 1024))))
    except ValueError:
        return 512 * 1024 * 1024


def write_stream(target: Path, stream: BinaryIO, max_bytes: int | None = None) -> int:
    """Copy an upload to disk in chunks and return the number of bytes written."""
    limit = max_upload_bytes() if max_bytes is None else max_bytes
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with target.open("wb") as handle:
            while True:
                chunk = stream.read(CHUNK_BYTES)
                if not chunk:
                    break
                written += len(chunk)
                if written > limit:
                    raise StorageError(
                        f"Upload exceeds the {limit // (1024 * 1024)} MiB limit for this endpoint."
                    )
                handle.write(chunk)
    except StorageError:
        target.unlink(missing_ok=True)
        raise
    if written == 0:
        target.unlink(missing_ok=True)
        raise StorageError("Uploaded file is empty.")
    return written


def copy_file(source: Path, target: Path) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return target.stat().st_size


def record_input(dataset_id: str, kind: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Store one input's facts and drop any preprocessing result it invalidates."""
    kind = safe_kind(kind)
    data = read_metadata(dataset_id)
    for existing in list(input_dir(dataset_id).glob(f"{STORED_STEMS[kind]}.*")):
        if existing.name != entry["storedName"]:
            existing.unlink(missing_ok=True)
    data["inputs"][kind] = entry
    data["preprocessing"] = None
    data["registration"] = None
    data["deviation"] = None
    shutil.rmtree(output_dir(dataset_id), ignore_errors=True)
    shutil.rmtree(view_dir(dataset_id), ignore_errors=True)
    write_metadata(dataset_id, data)
    return entry


def record_preprocessing(dataset_id: str, summary: dict[str, Any] | None) -> None:
    """Store a preprocessing run; alignment and deviation no longer describe these clouds."""
    data = read_metadata(dataset_id)
    data["preprocessing"] = summary
    data["registration"] = None
    data["deviation"] = None
    write_metadata(dataset_id, data)


def record_registration(dataset_id: str, summary: dict[str, Any] | None) -> None:
    """Store a registration run; any deviation result was measured against the old alignment."""
    data = read_metadata(dataset_id)
    data["registration"] = summary
    data["deviation"] = None
    write_metadata(dataset_id, data)


def record_deviation(dataset_id: str, summary: dict[str, Any] | None) -> None:
    data = read_metadata(dataset_id)
    data["deviation"] = summary
    write_metadata(dataset_id, data)


def record_analysis(dataset_id: str, run: dict[str, Any] | None) -> None:
    """Store the latest whole-pipeline run, whatever became of it.

    One record is kept, and it is the most recent attempt: a run in flight is written
    here as ``running`` so a second request can be refused, and a failed run replaces it
    with the error. The stage results it produced are not stored here -- those stay in
    ``preprocessing``, ``registration`` and ``deviation``, written by the stages
    themselves -- so a failed run leaves whatever the stages before it measured intact.
    """
    data = read_metadata(dataset_id)
    data["analysis"] = run
    write_metadata(dataset_id, data)


def read_analysis(dataset_id: str) -> dict[str, Any] | None:
    return read_metadata(dataset_id).get("analysis")


def input_entry(dataset_id: str, kind: str) -> dict[str, Any] | None:
    entry = read_metadata(dataset_id)["inputs"].get(safe_kind(kind))
    if entry is None:
        return None
    if not (input_dir(dataset_id) / entry["storedName"]).is_file():
        return None
    return entry


def input_file(dataset_id: str, kind: str) -> Path | None:
    entry = input_entry(dataset_id, kind)
    return None if entry is None else input_dir(dataset_id) / entry["storedName"]


def processed_file(dataset_id: str, kind: str, filename: str) -> Path | None:
    path = output_dir(dataset_id) / Path(filename).name
    return path if path.is_file() else None


def output_file(dataset_id: str, filename: str) -> Path | None:
    """One file from this dataset's pipeline output, or None when it is not on disk.

    Only the bare name is used, so a stored record can never point outside the dataset.
    """
    path = output_dir(dataset_id) / Path(filename).name
    return path if path.is_file() else None


def clear(dataset_id: str) -> None:
    shutil.rmtree(dataset_dir(dataset_id), ignore_errors=True)


def delete(dataset_id: str) -> None:
    """Remove the dataset folder for good; unlike ``clear``, a file left behind raises."""
    path = dataset_dir(dataset_id)
    if path.exists():
        shutil.rmtree(path)
