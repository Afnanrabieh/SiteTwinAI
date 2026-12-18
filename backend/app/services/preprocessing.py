"""Adapter that runs Student 1's validated Open3D preprocessing module.

The algorithms live in ``student1-data-preprocessing/sitetwin`` and are not
reimplemented here. This module resolves that package, calls it, and reshapes its
JSON report into the shape the API returns. Every number the API reports for a
preprocessing run is produced by that module from the actual input files.
"""

from __future__ import annotations

import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODULE_DIR = REPO_ROOT / "student1-data-preprocessing"
SAMPLE_FILENAMES = {"design": "design.ply", "as-built": "as_built.ply"}
PROCESSED_FILENAMES = {"design": "design_processed.ply", "as-built": "as_built_processed.ply"}
DOWNSAMPLED_FILENAMES = {
    "design": "design_downsampled.ply",
    "as-built": "as_built_downsampled.ply",
}
SUPPORTED_SUFFIXES = (".ply", ".pcd")

LOG = logging.getLogger(__name__)


class PreprocessingUnavailable(RuntimeError):
    """The preprocessing module or its dependencies cannot be imported."""


def module_dir() -> Path:
    """Directory that contains the ``sitetwin`` package."""
    override = os.getenv("SITETWIN_PREPROCESSING_DIR")
    return Path(override).expanduser().resolve() if override else DEFAULT_MODULE_DIR


@lru_cache(maxsize=1)
def _core() -> ModuleType:
    directory = module_dir()
    if not (directory / "sitetwin" / "core.py").is_file():
        raise PreprocessingUnavailable(
            f"Preprocessing module not found at {directory}. Set SITETWIN_PREPROCESSING_DIR "
            "to the directory that contains the sitetwin package."
        )
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    try:
        from sitetwin import core  # noqa: PLC0415 - resolved only after sys.path is set
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise PreprocessingUnavailable(
            "Could not import the preprocessing module. Install its dependencies with "
            f"'python -m pip install -r {module_dir() / 'requirements.txt'}' ({exc})."
        ) from exc
    return core


def available() -> bool:
    try:
        _core()
    except PreprocessingUnavailable:
        return False
    return True


def input_error() -> type[Exception]:
    """The exception the preprocessing module raises for unusable input."""
    return _core().DataError


def sample_dir() -> Path:
    """Directory holding the bundled synthetic pair.

    The committed copies live in the repository's ``sample-data/synthetic``. The
    preprocessing module's own ``data/synthetic`` is used as a fallback, because its
    generator writes a regenerated pair there.
    """
    shared = REPO_ROOT / "sample-data" / "synthetic"
    if (shared / SAMPLE_FILENAMES["design"]).is_file():
        return shared
    return module_dir() / "data" / "synthetic"


def sample_path(kind: str) -> Path:
    path = sample_dir() / SAMPLE_FILENAMES[kind]
    if not path.is_file():
        raise PreprocessingUnavailable(f"Bundled sample file is missing: {path}")
    return path


def inspect_cloud(path: Path) -> dict[str, Any]:
    """Decode a stored cloud and report what it actually contains."""
    core = _core()
    cloud = core.load_cloud(path)
    return {
        "pointCount": len(cloud.points),
        "bounds": core.bounds(cloud),
        "hasColors": bool(cloud.has_colors()),
        "hasNormals": bool(cloud.has_normals()),
    }


def convert_to_ply(source: Path, target: Path) -> None:
    """Write a PLY copy of a stored cloud so the browser viewer can decode it."""
    core = _core()
    core.save_cloud(target, core.load_cloud(source))


def run(
    design: Path,
    as_built: Path,
    output_dir: Path,
    *,
    voxel_size: float,
    nb_neighbors: int,
    std_ratio: float,
    design_unit: str = "m",
    as_built_unit: str = "m",
    output_unit: str = "m",
) -> dict[str, Any]:
    """Run the preprocessing pipeline and return its unmodified JSON report."""
    core = _core()
    config = core.Config(
        design_unit=design_unit,
        as_built_unit=as_built_unit,
        output_unit=output_unit,
        voxel_size=voxel_size,
        nb_neighbors=nb_neighbors,
        std_ratio=std_ratio,
    )
    return core.run_pipeline(design, as_built, output_dir, config)


def _dataset_summary(kind: str, entry: dict[str, Any]) -> dict[str, Any]:
    original = entry["original_points"]
    final = entry["final_points"]
    return {
        "kind": kind,
        "sourceFile": Path(entry["input_file"]).name,
        "processedFile": Path(entry["output_file"]).name,
        "sourceUnit": entry["source_unit"],
        "outputUnit": entry["output_unit"],
        "originalPoints": original,
        "downsampledPoints": entry["downsampled_points"],
        "finalPoints": final,
        "downsamplingReductionPercent": entry["downsampling_reduction_percent"],
        "outliersRemoved": entry["outliers_removed"],
        "outlierRemovalPercent": entry["outlier_removal_percent"],
        "totalReductionPercent": 100 * (original - final) / original,
        "boundsBefore": entry["bounds_before"],
        "boundsAfter": entry["bounds_after"],
        "timingsSeconds": entry["timings_seconds"],
        "hasColors": bool(entry["attributes"]["colors"]),
        "hasNormals": bool(entry["attributes"]["normals"]),
        "warnings": list(entry["warnings"]),
    }


def summarize(report: dict[str, Any], dataset_id: str, completed_at: str) -> dict[str, Any]:
    """Reshape the module's report into the API contract."""
    parameters = report["parameters"]
    return {
        "datasetId": dataset_id,
        "status": "completed",
        "completedAt": completed_at,
        "schemaVersion": report["schema_version"],
        "open3dVersion": report["open3d_version"],
        "alignment": report["alignment"],
        "totalSeconds": report["total_pipeline_seconds"],
        "parameters": {
            "voxelSize": parameters["voxel_size"],
            "nbNeighbors": parameters["nb_neighbors"],
            "stdRatio": parameters["std_ratio"],
            "designUnit": parameters["design_unit"],
            "asBuiltUnit": parameters["as_built_unit"],
            "outputUnit": parameters["output_unit"],
        },
        "datasets": [
            _dataset_summary("design", report["datasets"]["design"]),
            _dataset_summary("as-built", report["datasets"]["as_built"]),
        ],
    }


def write_voxel_stage(
    source: Path,
    target: Path,
    *,
    source_unit: str,
    output_unit: str,
    voxel_size: float,
) -> int:
    """Save the cloud as it stands between the pipeline's two filters.

    ``run_pipeline`` keeps only the final cloud, so the state after voxel downsampling
    but before statistical outlier removal cannot be drawn from its output. This calls
    the same module functions, in the same order and with the same parameters, that the
    pipeline's own voxel stage calls; it is that stage re-run, not a second algorithm.
    The caller checks the returned count against the count the pipeline reported.
    """
    core = _core()
    converted, _ = core.convert_units(core.load_cloud(source), source_unit, output_unit)
    reduced = core.downsample(converted, voxel_size)
    core.save_cloud(target, reduced)
    return len(reduced.points)


def attach_voxel_stage(
    summary: dict[str, Any], sources: dict[str, Path], output_dir: Path
) -> dict[str, Any]:
    """Add a viewable voxel-only cloud to each dataset of a completed run.

    ``downsampledFile`` stays ``None`` when the intermediate cannot be produced or its
    point count disagrees with the pipeline's own figure, so the page reports the stage
    as unavailable rather than drawing a cloud that contradicts the number beside it.
    """
    voxel_size = summary["parameters"]["voxelSize"]
    for dataset in summary["datasets"]:
        kind = dataset["kind"]
        dataset["downsampledFile"] = None
        source = sources.get(kind)
        if source is None:
            continue
        target = Path(output_dir) / DOWNSAMPLED_FILENAMES[kind]
        try:
            count = write_voxel_stage(
                source,
                target,
                source_unit=dataset["sourceUnit"],
                output_unit=dataset["outputUnit"],
                voxel_size=voxel_size,
            )
        except Exception as exc:  # noqa: BLE001 - an optional view must not fail the run
            LOG.warning("Could not write the voxel-only %s cloud: %s", kind, exc)
            target.unlink(missing_ok=True)
            continue
        if count != dataset["downsampledPoints"]:
            LOG.warning(
                "Voxel-only %s cloud has %d points but the run reported %d; discarding it.",
                kind,
                count,
                dataset["downsampledPoints"],
            )
            target.unlink(missing_ok=True)
            continue
        dataset["downsampledFile"] = target.name
    return summary
