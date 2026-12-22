"""Adapter that runs Student 3's validated deviation-detection module.

The comparison itself lives in ``student3-deviation-detection/stage3_deviation.py``:
nearest-design-point distances signed by the design normal, DBSCAN clustering of the
points outside tolerance, and the separate pass that finds design surfaces the scan
never observed. None of that is reimplemented here. This module resolves that script,
calls its ``analyze`` and ``write_outputs`` entry points — the same two the command line
calls — and renames the keys of what they return to the API contract.

Every region description is the module's own wording, carried through unchanged.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODULE_DIR = REPO_ROOT / "student3-deviation-detection"
REPORT_FILENAME = "deviation_report.json"
CLUSTERS_FILENAME = "deviation_clusters.csv"
HEATMAP_FILENAME = "deviation_heatmap.html"

LOG = logging.getLogger(__name__)


class DeviationUnavailable(RuntimeError):
    """The deviation module or its dependencies cannot be imported."""


def module_dir() -> Path:
    override = os.getenv("SITETWIN_DEVIATION_DIR")
    return Path(override).expanduser().resolve() if override else DEFAULT_MODULE_DIR


@lru_cache(maxsize=1)
def _module() -> ModuleType:
    directory = module_dir()
    if not (directory / "stage3_deviation.py").is_file():
        raise DeviationUnavailable(
            f"Deviation module not found at {directory}. Set SITETWIN_DEVIATION_DIR to "
            "the directory that contains stage3_deviation.py."
        )
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    try:
        import stage3_deviation  # noqa: PLC0415 - resolved only after sys.path is set
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DeviationUnavailable(
            "Could not import the deviation module. Install its dependencies "
            f"(open3d, numpy, scipy, plotly) in the environment running FastAPI ({exc})."
        ) from exc
    return stage3_deviation


def available() -> bool:
    try:
        _module()
    except DeviationUnavailable:
        return False
    return True


def input_error() -> tuple[type[Exception], ...]:
    """Exceptions the module raises for unusable or non-overlapping input."""
    return (FileNotFoundError, ValueError)


# The module names every summary key in snake_case; the API serves camelCase.
SUMMARY_KEYS = {
    "scan_points_analyzed": "scanPointsAnalyzed",
    "design_points": "designPoints",
    "threshold_m": "thresholdM",
    "within_tolerance_pct": "withinTolerancePercent",
    "structural_deviation_pct": "structuralDeviationPercent",
    "scan_points_object_pct": "objectPointsPercent",
    "mean_abs_deviation_m": "meanAbsDeviationM",
    "median_abs_deviation_m": "medianAbsDeviationM",
    "p95_abs_deviation_m": "p95AbsDeviationM",
    "deviating_regions": "deviatingRegions",
    "object_regions": "objectRegions",
    "not_observed_regions": "notObservedRegions",
    "design_points_in_scanned_area": "designPointsInScannedArea",
    "design_points_not_observed_pct": "designPointsNotObservedPercent",
}

REGION_KEYS = {
    "id": "id",
    "type": "type",
    "severity": "severity",
    "points": "points",
    "centroid": "centroid",
    "size_xyz_m": "sizeXyzM",
    "mean_deviation_m": "meanDeviationM",
    "max_abs_deviation_m": "maxAbsDeviationM",
    "description": "description",
}


def _rename(source: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    return {mapping[key]: value for key, value in source.items() if key in mapping}


def run(
    design: Path,
    aligned: Path,
    output_dir: Path,
    *,
    threshold: float = 0.05,
    object_distance: float = 0.30,
    missing_distance: float = 0.15,
    voxel: float = 0.02,
    eps: float = 0.10,
    min_points: int = 30,
    min_region_points: int = 150,
    heatmap_vmax: float = 0.30,
) -> dict[str, Any]:
    """Compare the aligned scan against the design and report the regions found."""
    module = _module()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    result = module.analyze(
        str(design),
        str(aligned),
        threshold=threshold,
        object_distance=object_distance,
        missing_distance=missing_distance,
        voxel=voxel,
        eps=eps,
        min_points=min_points,
        min_region_points=min_region_points,
    )
    analysis_seconds = time.perf_counter() - started

    step = time.perf_counter()
    heatmap_written = True
    try:
        written = module.write_outputs(result, str(output_dir), vmax=heatmap_vmax)
    except Exception as exc:  # noqa: BLE001 - the measurements must survive a plotting failure
        LOG.warning("Could not write the deviation heatmap: %s", exc)
        heatmap_written = False
        written = module.write_outputs(result, str(output_dir), vmax=heatmap_vmax, heatmap=False)
    outputs_seconds = time.perf_counter() - step

    return {
        "parameters": {
            "thresholdM": float(threshold),
            "objectDistanceM": float(object_distance),
            "missingDistanceM": float(missing_distance),
            "voxelSize": float(voxel),
            "eps": float(eps),
            "minPoints": int(min_points),
            "minRegionPoints": int(min_region_points),
        },
        "summary": _rename(result["summary"], SUMMARY_KEYS),
        "regions": [_rename(region, REGION_KEYS) for region in result["regions"]],
        "designFile": Path(design).name,
        "alignedFile": Path(aligned).name,
        "reportFile": Path(written["report"]).name,
        "clustersFile": Path(written["clusters"]).name,
        "heatmapFile": Path(written["heatmap"]).name if heatmap_written else None,
        "timingsSeconds": {"analysis": analysis_seconds, "outputs": outputs_seconds},
        "totalSeconds": time.perf_counter() - started,
    }


def summarize(report: dict[str, Any], dataset_id: str, completed_at: str) -> dict[str, Any]:
    return {
        "datasetId": dataset_id,
        "status": "completed",
        "completedAt": completed_at,
        **report,
    }
