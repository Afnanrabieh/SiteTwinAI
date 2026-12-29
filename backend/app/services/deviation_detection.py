"""Adapter that runs Student 3's validated deviation-detection module.

The comparison itself lives in ``student3-deviation-detection/stage3_deviation.py``:
nearest-design-point distances signed by the design normal, DBSCAN clustering of the
points outside tolerance, and the separate pass that finds design surfaces the scan
never observed. None of that is reimplemented here. This module resolves that script,
calls its ``analyze`` and ``write_outputs`` entry points — the same two the command line
calls — and renames the keys of what they return to the API contract. Before calling them
it makes sparse clouds suit the module's tuning; ``deviation_sampling`` explains why.

Every region description is the module's own wording, carried through unchanged.
"""

from __future__ import annotations

import logging
import os
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from app.services import deviation_sampling as sampling

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MODULE_DIR = REPO_ROOT / "student3-deviation-detection"
REPORT_FILENAME = "deviation_report.json"
CLUSTERS_FILENAME = "deviation_clusters.csv"
HEATMAP_FILENAME = "deviation_heatmap.html"
HEATMAP_CLOUD_FILENAME = "deviation_heatmap_cloud.ply"
HEATMAP_IMAGE_FILENAME = "deviation_heatmap.png"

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


def _compare(
    module: ModuleType,
    design: Path,
    aligned: Path,
    *,
    fill_design: bool,
    adapt_objects: bool,
    eps: float | None,
    min_points: int | None,
    min_region_points: int | None,
    threshold: float,
    object_distance: float,
    missing_distance: float,
    voxel: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call the module's comparison on clouds and settings that suit their point spacing.

    Returns the module's result and what was done to get it. A setting left as ``None`` is
    chosen from the scan's measured spacing; a setting the caller gave is used as given.
    """
    import numpy as np
    import open3d as o3d

    def points_of(path: Path) -> Any:
        return np.asarray(o3d.io.read_point_cloud(str(path)).voxel_down_sample(voxel).points)

    design_points, scan_points = points_of(design), points_of(aligned)
    design_spacing = sampling.surface_spacing(design_points)
    scan_spacing = sampling.surface_spacing(scan_points)
    chosen = sampling.structural_settings(scan_spacing)
    settings = {
        "eps": float(chosen["eps"] if eps is None else eps),
        "min_points": int(chosen["min_points"] if min_points is None else min_points),
        "min_region_points": int(chosen["min_region_points"] if min_region_points is None else min_region_points),
    }
    filled = fill_design and sampling.needs_filling(design_spacing)

    with tempfile.TemporaryDirectory(prefix="sitetwin-design-") as folder:
        design_file = Path(design)
        if filled:
            surface = sampling.fill_surface(design_points, design_spacing)
            design_file = Path(folder) / "design_surface.ply"
            cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(surface))
            if not o3d.io.write_point_cloud(str(design_file), cloud):
                raise RuntimeError("Could not write the filled design surface.")
        result = module.analyze(
            str(design_file), str(aligned), threshold=threshold, object_distance=object_distance,
            missing_distance=missing_distance, voxel=voxel, **settings,
        )

    objects = sampling.object_settings(scan_spacing)
    adapted_objects = adapt_objects and objects != sampling.REFERENCE_OBJECT
    if adapted_objects:
        _find_objects_again(module, result, object_distance, objects)
    return result, {
        "designSpacingM": design_spacing,
        "scanSpacingM": scan_spacing,
        "designFilled": bool(filled),
        "objectsAdapted": bool(adapted_objects),
        "settings": settings,
    }


def _find_objects_again(
    module: ModuleType, result: dict[str, Any], object_distance: float, settings: dict[str, Any]
) -> None:
    """Repeat the module's object pass with settings that suit the scan's spacing.

    ``analyze`` offers no parameters for that pass, and its fixed ones find nothing in a
    sparse scan. The module's own function is called; only its arguments differ.
    """
    import numpy as np

    design_points, scan_points = result["design_points"], result["scan_points"]
    distance, _, _ = module.measure(design_points, np.zeros_like(design_points), scan_points)
    objects = module.object_regions(scan_points, distance, object_distance, **settings)
    kept = [region for region in result["regions"] if region["type"] != "object_not_in_design"]
    result["regions"] = sorted(kept + objects, key=lambda region: -region["points"])
    for index, region in enumerate(result["regions"], 1):
        region["id"] = index
    result["summary"]["object_regions"] = len(objects)


def _clustering(result: dict[str, Any]) -> dict[str, int]:
    """How many points past tolerance belong to a structural region, and how many do not."""
    summary = result["summary"]
    structural = round(summary["scan_points_analyzed"] * summary["structural_deviation_pct"] / 100)
    grouped = sum(
        region["points"] for region in result["regions"]
        if region["type"] in ("extra_or_displaced", "recessed_or_missing_material")
    )
    return {"structuralPoints": structural, "groupedPoints": grouped, "ungroupedPoints": structural - grouped}


def run(
    design: Path,
    aligned: Path,
    output_dir: Path,
    *,
    threshold: float = 0.05,
    object_distance: float = 0.30,
    missing_distance: float = 0.15,
    voxel: float = 0.02,
    eps: float | None = None,
    min_points: int | None = None,
    min_region_points: int | None = None,
    heatmap_vmax: float = 0.30,
) -> dict[str, Any]:
    """Compare the aligned scan against the design and report the regions found."""
    module = _module()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    result, sampled = _compare(
        module,
        Path(design),
        Path(aligned),
        fill_design=True,
        adapt_objects=True,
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
    extras = {"heatmap_cloud": False, "heatmap_image": False}
    try:
        written = module.write_outputs(result, str(output_dir), vmax=heatmap_vmax, **extras)
    except Exception as exc:  # noqa: BLE001 - the measurements must survive a plotting failure
        LOG.warning("Could not write the deviation heatmap: %s", exc)
        heatmap_written = False
        written = module.write_outputs(result, str(output_dir), vmax=heatmap_vmax, heatmap=False, **extras)
    heatmap_files = _write_heatmap_extras(module, result, output_dir, heatmap_vmax)
    outputs_seconds = time.perf_counter() - step

    return {
        "parameters": {
            "thresholdM": float(threshold),
            "objectDistanceM": float(object_distance),
            "missingDistanceM": float(missing_distance),
            "voxelSize": float(voxel),
            "eps": sampled["settings"]["eps"],
            "minPoints": sampled["settings"]["min_points"],
            "minRegionPoints": sampled["settings"]["min_region_points"],
        },
        "sampling": {key: value for key, value in sampled.items() if key != "settings"},
        "clustering": _clustering(result),
        "summary": _rename(result["summary"], SUMMARY_KEYS),
        "regions": [_rename(region, REGION_KEYS) for region in result["regions"]],
        "designFile": Path(design).name,
        "alignedFile": Path(aligned).name,
        "reportFile": Path(written["report"]).name,
        "clustersFile": Path(written["clusters"]).name,
        "heatmapFile": Path(written["heatmap"]).name if heatmap_written else None,
        **heatmap_files,
        "heatmap": heatmap_legend(module, heatmap_vmax, result),
        "timingsSeconds": {"analysis": analysis_seconds, "outputs": outputs_seconds},
        "totalSeconds": time.perf_counter() - started,
    }


def _write_heatmap_extras(module: ModuleType, result: dict[str, Any], output_dir: Path, vmax: float) -> dict[str, str | None]:
    """The coloured heatmap cloud and the static heatmap image, each on its own.

    Either can fail (no matplotlib, an older module without the writer) without taking the
    measurements or the other file with it; a missing file is reported as null.
    """
    files: dict[str, str | None] = {"heatmapCloudFile": None, "heatmapImageFile": None}
    for key, writer in (("heatmapCloudFile", "write_heatmap_cloud"), ("heatmapImageFile", "write_heatmap_image")):
        if not hasattr(module, writer):
            continue
        try:
            files[key] = Path(getattr(module, writer)(result, str(output_dir), vmax)).name
        except Exception as exc:  # noqa: BLE001 - a missing picture must not lose the measurements
            LOG.warning("Could not write %s: %s", writer, exc)
    return files


def heatmap_legend(module: ModuleType, vmax: float, result: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The colour scale the heatmap was drawn with, so a legend can show exactly that mapping."""
    if not hasattr(module, "heatmap_colorscale"):
        return None
    try:
        stops = module.heatmap_colorscale()
    except Exception:  # noqa: BLE001
        return None
    points = None
    if result is not None and hasattr(module, "heatmap_sample"):
        points = int(len(module.heatmap_sample(result)[0]))
    return {
        "colorscale": "Turbo",
        "vmaxM": float(vmax),
        "valueKind": "absolute",
        "stops": [{"position": float(t), "color": str(c)} for t, c in stops],
        "cloudPoints": points,
    }


class ReproductionMismatch(RuntimeError):
    """The files on disk no longer reproduce the recorded run."""


def _close(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))
    return a == b


def reproduce(design: Path, aligned: Path, record: dict[str, Any], output_dir: Path) -> dict[str, Path]:
    """Write the heatmap cloud and image for a run recorded before those files existed.

    The module is run again on the same files with the run's own recorded parameters, and
    its summary must equal the recorded summary in every field. Only then are the files
    written: a summary that differs means the inputs changed, and a heatmap drawn from them
    would describe some other run.
    """
    module = _module()
    params = record["parameters"]
    # A run recorded before the design was filled is repeated the way it was measured.
    sampled = record.get("sampling") or {}
    result, _ = _compare(
        module, Path(design), Path(aligned),
        fill_design=bool(sampled.get("designFilled")), adapt_objects=bool(sampled.get("objectsAdapted")),
        threshold=params["thresholdM"], object_distance=params["objectDistanceM"],
        missing_distance=params["missingDistanceM"], voxel=params["voxelSize"],
        eps=params["eps"], min_points=params["minPoints"], min_region_points=params["minRegionPoints"],
    )
    summary = _rename(result["summary"], SUMMARY_KEYS)
    expected = record["summary"]
    different = [key for key in expected if key in summary and not _close(summary[key], expected[key])]
    if different or len(result["regions"]) != len(record.get("regions", [])):
        raise ReproductionMismatch(
            "The files on disk no longer reproduce this run (" + ", ".join(different or ["regions"]) + " differ)."
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    vmax = float((record.get("heatmap") or {}).get("vmaxM") or 0.30)
    files = _write_heatmap_extras(module, result, output_dir, vmax)
    written = {
        role: output_dir / name
        for role, name in (("heatmapCloud", files["heatmapCloudFile"]), ("heatmapImage", files["heatmapImageFile"]))
        if name
    }
    return written


def legend_for(vmax: float) -> dict[str, Any] | None:
    try:
        return heatmap_legend(_module(), vmax)
    except DeviationUnavailable:
        return None


def summarize(report: dict[str, Any], dataset_id: str, completed_at: str) -> dict[str, Any]:
    return {
        "datasetId": dataset_id,
        "status": "completed",
        "completedAt": completed_at,
        **report,
    }
