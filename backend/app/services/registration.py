"""Adapter for the two validated registration methods in this repository.

Neither algorithm is reimplemented here. This module resolves the student modules, calls
them, and reshapes what they measured into one API contract:

``gravity``
    ``student3-deviation-detection/registration_fix.py``. Both clouds are Z-up, so the
    remaining freedom is mostly a yaw rotation and a translation. It tries the four yaw
    candidates, finds each one's translation by FFT cross-correlation of occupancy grids,
    refines with multi-scale point-to-plane ICP, and scores every candidate in both
    directions. It reports how far ahead the winning candidate is, so an ambiguous
    orientation can be seen rather than guessed at.

``fpfh``
    The ``registration`` package: FPFH features, global RANSAC, then ICP refinement.

The default is ``gravity`` because it is the method that holds up on this project's data.
On clouds whose walls are near-symmetric, feature matching can lock onto a false
orientation and return an alignment worse than no alignment at all; the module docstring
in ``registration_fix.py`` records that failure, and it is reproducible on the bundled
synthetic pair. Both are offered, and every run reports its own before-and-after fitness
so the caller can see which happened.

Two things the command-line entry points do are deliberately not done here. The
``registration`` package's ``APPLY_TEST_TRANSFORMATION`` step rotates the scan by a known
amount so the module can measure itself against that known answer; a real run must align
the scan as recorded, so that step is skipped and no accuracy figure is reported. Its
``visualize`` step opens a desktop window, which a server has no business doing.
"""

from __future__ import annotations

import copy
import logging
import os
import sys
import time
from functools import lru_cache
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Literal

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FPFH_DIR = REPO_ROOT / "registration"
DEFAULT_GRAVITY_DIR = REPO_ROOT / "student3-deviation-detection"
ALIGNED_FILENAME = "aligned_source.ply"
TRANSFORMATION_FILENAME = "transformation.npy"

Method = Literal["gravity", "fpfh"]
METHODS: tuple[Method, ...] = ("gravity", "fpfh")
DEFAULT_METHOD: Method = "gravity"

LOG = logging.getLogger(__name__)


class RegistrationUnavailable(RuntimeError):
    """A registration module or its dependencies cannot be imported."""


def fpfh_dir() -> Path:
    override = os.getenv("SITETWIN_REGISTRATION_DIR")
    return Path(override).expanduser().resolve() if override else DEFAULT_FPFH_DIR


def gravity_dir() -> Path:
    override = os.getenv("SITETWIN_GRAVITY_REGISTRATION_DIR")
    return Path(override).expanduser().resolve() if override else DEFAULT_GRAVITY_DIR


@lru_cache(maxsize=1)
def _fpfh_modules() -> SimpleNamespace:
    directory = fpfh_dir()
    if not (directory / "icp.py").is_file():
        raise RegistrationUnavailable(
            f"Registration module not found at {directory}. Set SITETWIN_REGISTRATION_DIR "
            "to the directory that contains icp.py."
        )
    # The module imports its siblings by bare name (``from config import ...``), so its
    # own directory has to be importable before any of it can be loaded.
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    try:
        import config  # noqa: PLC0415 - resolved only after sys.path is set
        import evaluation  # noqa: PLC0415
        import features  # noqa: PLC0415
        import icp  # noqa: PLC0415
        import loader  # noqa: PLC0415
        import ransac  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RegistrationUnavailable(
            "Could not import the registration module. Install its dependencies with "
            f"'python -m pip install -r {directory / 'requirements.txt'}' ({exc})."
        ) from exc
    return SimpleNamespace(
        config=config, evaluation=evaluation, features=features, icp=icp,
        loader=loader, ransac=ransac,
    )


@lru_cache(maxsize=1)
def _gravity_module() -> ModuleType:
    directory = gravity_dir()
    if not (directory / "registration_fix.py").is_file():
        raise RegistrationUnavailable(
            f"Gravity-aware registration not found at {directory}. Set "
            "SITETWIN_GRAVITY_REGISTRATION_DIR to the directory with registration_fix.py."
        )
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    try:
        import registration_fix  # noqa: PLC0415 - resolved only after sys.path is set
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RegistrationUnavailable(
            "Could not import the gravity-aware registration module. Install its "
            f"dependencies (open3d, numpy, scipy) in the FastAPI environment ({exc})."
        ) from exc
    return registration_fix


def available(method: Method | None = None) -> bool:
    """Whether a method can run; with no argument, whether any method can."""
    wanted = METHODS if method is None else (method,)
    for name in wanted:
        try:
            _gravity_module() if name == "gravity" else _fpfh_modules()
        except RegistrationUnavailable:
            continue
        return True
    return False


def methods_available() -> list[str]:
    return [name for name in METHODS if available(name)]  # type: ignore[arg-type]


def defaults() -> dict[str, float]:
    """The FPFH module's own configured parameters, used when the caller sends none."""
    config = _fpfh_modules().config
    return {
        "voxelSize": float(config.VOXEL_SIZE),
        "ransacDistance": float(config.RANSAC_DISTANCE),
        "icpDistance": float(config.ICP_DISTANCE),
        "evaluationDistance": float(config.EVALUATION_DISTANCE),
    }


def input_error() -> tuple[type[Exception], ...]:
    """Exceptions the modules raise for unusable input."""
    return (FileNotFoundError, ValueError)


def _metrics(fitness: float, rmse: float, correspondences: int) -> dict[str, Any]:
    """Fitness is meaningful on its own; an RMSE over no matched points is not."""
    return {
        "fitness": float(fitness),
        "inlierRmse": float(rmse) if fitness > 0 else None,
        "correspondences": int(correspondences),
    }


def _from_result(result: Any) -> dict[str, Any]:
    return _metrics(result.fitness, result.inlier_rmse, len(result.correspondence_set))


#: Fitness moves by a few hundredths of a percent whenever points shift at all. A drop this
#: small on a pair that was already aligned is not a worse fit.
FITNESS_NOISE = 0.002


def _verdict(
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    ambiguous: bool = False,
    margin: float | None = None,
) -> dict[str, Any]:
    """Did aligning help? Both figures are scored the same way within one run."""
    rmse_change = (
        after["inlierRmse"] - before["inlierRmse"]
        if after["inlierRmse"] is not None and before["inlierRmse"] is not None
        else None
    )
    return {
        "improved": after["fitness"] >= before["fitness"] - FITNESS_NOISE,
        "fitnessChange": after["fitness"] - before["fitness"],
        "rmseChange": rmse_change,
        "ambiguous": ambiguous,
        "marginToSecond": margin,
    }


def _movement(magnitude: dict[str, Any]) -> dict[str, Any]:
    """The module names these in snake_case; the API serves camelCase."""
    return {
        "rotationDegrees": magnitude["rotation_degrees"],
        "translationMeters": magnitude["translation_meters"],
    }


def _write_outputs(aligned: Any, transformation: Any, output_dir: Path) -> tuple[str, str]:
    import numpy as np
    import open3d as o3d

    aligned_path = output_dir / ALIGNED_FILENAME
    if not o3d.io.write_point_cloud(str(aligned_path), aligned):
        raise RuntimeError(f"Could not write the aligned cloud to {aligned_path.name}.")
    transformation_path = output_dir / TRANSFORMATION_FILENAME
    np.save(transformation_path, np.asarray(transformation))
    return aligned_path.name, transformation_path.name


def _run_gravity(
    design: Path,
    as_built: Path,
    output_dir: Path,
    *,
    evaluation_distance: float,
    coarse_voxel: float,
    wall_offset_degrees: float,
    ambiguous_margin: float,
) -> dict[str, Any]:
    import numpy as np
    import open3d as o3d

    module = _gravity_module()
    magnitude = _fpfh_modules().evaluation.transformation_magnitude

    started = time.perf_counter()
    outcome = module.align(
        str(design),
        str(as_built),
        distance=evaluation_distance,
        voxel_coarse=coarse_voxel,
        wall_offset_deg=wall_offset_degrees,
        ambiguous_margin=ambiguous_margin,
    )
    best = outcome["best"]
    transformation = np.asarray(best["transformation"])

    before = _metrics(
        outcome["before"]["fitness"], outcome["before"]["rmse"], outcome["before"]["correspondences"]
    )
    after = _metrics(best["fitness"], best["rmse"], best["correspondences"])

    aligned = o3d.io.read_point_cloud(str(as_built))
    aligned.transform(transformation)
    aligned_file, transformation_file = _write_outputs(aligned, transformation, output_dir)

    steps = [
        {
            "label": f"Yaw {int(candidate['yaw'])}\u00b0",
            "yawDegrees": float(candidate["yaw"]),
            "fitness": float(candidate["fitness"]),
            "inlierRmse": float(candidate["rmse"]) if candidate["fitness"] > 0 else None,
            "correspondences": int(candidate["correspondences"]),
            "scanMatchedPercent": float(candidate["asbuilt_matches_design"]) * 100,
            "designCoveredPercent": float(candidate["design_covered_by_asbuilt"]) * 100,
            "selected": candidate["yaw"] == best["yaw"],
        }
        for candidate in outcome["candidates"]
    ]

    return {
        "method": "gravity",
        "open3dVersion": str(o3d.__version__),
        "parameters": {
            "evaluationDistance": float(evaluation_distance),
            "coarseVoxel": float(coarse_voxel),
            "wallOffsetDegrees": float(wall_offset_degrees),
            "ambiguousMargin": float(ambiguous_margin),
        },
        "source": {
            "kind": "as-built",
            "file": Path(as_built).name,
            "points": int(outcome["asbuilt_points"]),
            "downsampledPoints": int(outcome["asbuilt_points_scored"]),
        },
        "target": {
            "kind": "design",
            "file": Path(design).name,
            "points": int(outcome["design_points"]),
            "downsampledPoints": int(outcome["design_points_scored"]),
        },
        "before": before,
        "after": after,
        "steps": steps,
        "verdict": _verdict(
            before,
            after,
            ambiguous=bool(outcome["ambiguous_with_second"]),
            margin=float(outcome["fitness_margin_to_second"]),
        ),
        "transformation": transformation.tolist(),
        "movement": _movement(magnitude(transformation)),
        "alignedFile": aligned_file,
        "transformationFile": transformation_file,
        "timingsSeconds": {"align": float(outcome["seconds"])},
        "totalSeconds": time.perf_counter() - started,
    }


def _run_fpfh(
    design: Path,
    as_built: Path,
    output_dir: Path,
    *,
    voxel_size: float,
    ransac_distance: float,
    icp_distance: float,
    evaluation_distance: float,
) -> dict[str, Any]:
    import numpy as np
    import open3d as o3d

    modules = _fpfh_modules()
    o3d.utility.random.seed(42)

    started = time.perf_counter()
    source = modules.loader.load_point_cloud(Path(as_built))
    target = modules.loader.load_point_cloud(Path(design))
    load_seconds = time.perf_counter() - started

    step = time.perf_counter()
    source_down, source_features = modules.features.prepare_point_cloud(copy.deepcopy(source), voxel_size)
    target_down, target_features = modules.features.prepare_point_cloud(copy.deepcopy(target), voxel_size)
    prepare_seconds = time.perf_counter() - step

    step = time.perf_counter()
    ransac_result = modules.ransac.run_ransac(
        source_down, target_down, source_features, target_features, ransac_distance
    )
    ransac_seconds = time.perf_counter() - step
    if ransac_result.fitness <= 0:
        raise RuntimeError(
            "RANSAC found no alignment between the two clouds. They may not overlap, or "
            "the voxel size may be too large for their level of detail."
        )

    step = time.perf_counter()
    icp_result = modules.icp.run_icp(
        copy.deepcopy(source), copy.deepcopy(target), ransac_result.transformation, icp_distance
    )
    icp_seconds = time.perf_counter() - step
    if icp_result.fitness <= 0:
        raise RuntimeError("ICP found no correspondences after the global alignment.")

    step = time.perf_counter()
    before_raw = modules.evaluation.evaluate(
        source, target, np.eye(4), "Before registration", evaluation_distance
    )
    ransac_raw = modules.evaluation.evaluate(
        source, target, ransac_result.transformation, "After RANSAC", evaluation_distance
    )
    icp_raw = modules.evaluation.evaluate(
        source, target, icp_result.transformation, "After ICP", evaluation_distance
    )
    evaluate_seconds = time.perf_counter() - step

    def shaped(raw: dict[str, Any]) -> dict[str, Any]:
        return {
            "fitness": float(raw["fitness"]),
            "inlierRmse": raw["inlier_rmse"],
            "correspondences": int(raw["correspondences"]),
        }

    before, after = shaped(before_raw), shaped(icp_raw)
    transformation = np.asarray(icp_result.transformation)

    aligned = copy.deepcopy(source)
    aligned.transform(transformation)
    aligned_file, transformation_file = _write_outputs(aligned, transformation, output_dir)

    return {
        "method": "fpfh",
        "open3dVersion": str(o3d.__version__),
        "parameters": {
            "evaluationDistance": float(evaluation_distance),
            "voxelSize": float(voxel_size),
            "ransacDistance": float(ransac_distance),
            "icpDistance": float(icp_distance),
        },
        "source": {
            "kind": "as-built",
            "file": Path(as_built).name,
            "points": len(source.points),
            "downsampledPoints": len(source_down.points),
        },
        "target": {
            "kind": "design",
            "file": Path(design).name,
            "points": len(target.points),
            "downsampledPoints": len(target_down.points),
        },
        "before": before,
        "after": after,
        "steps": [
            {"label": "Global RANSAC", "selected": False, **shaped(ransac_raw)},
            {"label": "ICP refinement", "selected": True, **after},
        ],
        "verdict": _verdict(before, after),
        "transformation": transformation.tolist(),
        "movement": _movement(modules.evaluation.transformation_magnitude(transformation)),
        "alignedFile": aligned_file,
        "transformationFile": transformation_file,
        "timingsSeconds": {
            "load": load_seconds,
            "prepare_and_features": prepare_seconds,
            "ransac": ransac_seconds,
            "icp": icp_seconds,
            "evaluate": evaluate_seconds,
        },
        "totalSeconds": time.perf_counter() - started,
    }


def run(
    design: Path,
    as_built: Path,
    output_dir: Path,
    *,
    method: Method = DEFAULT_METHOD,
    voxel_size: float | None = None,
    ransac_distance: float | None = None,
    icp_distance: float | None = None,
    evaluation_distance: float | None = None,
    coarse_voxel: float = 0.1,
    wall_offset_degrees: float = 1.0,
    ambiguous_margin: float = 0.05,
) -> dict[str, Any]:
    """Align the as-built scan onto the design model and report what was measured.

    The scan is the cloud that moves (Open3D's *source*) and the design is held fixed
    (its *target*), so the aligned output is the scan in design coordinates.
    """
    if method not in METHODS:
        raise ValueError(f"Unknown registration method {method!r}; expected one of {list(METHODS)}.")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    settings = defaults()
    evaluation_max = (
        settings["evaluationDistance"] if evaluation_distance is None else float(evaluation_distance)
    )

    if method == "gravity":
        return _run_gravity(
            design,
            as_built,
            output_dir,
            evaluation_distance=evaluation_max,
            coarse_voxel=float(coarse_voxel),
            wall_offset_degrees=float(wall_offset_degrees),
            ambiguous_margin=float(ambiguous_margin),
        )
    return _run_fpfh(
        design,
        as_built,
        output_dir,
        voxel_size=settings["voxelSize"] if voxel_size is None else float(voxel_size),
        ransac_distance=settings["ransacDistance"] if ransac_distance is None else float(ransac_distance),
        icp_distance=settings["icpDistance"] if icp_distance is None else float(icp_distance),
        evaluation_distance=evaluation_max,
    )


def summarize(report: dict[str, Any], dataset_id: str, completed_at: str) -> dict[str, Any]:
    """Add the identifying fields the API contract carries alongside the measurements."""
    return {
        "datasetId": dataset_id,
        "status": "completed",
        "completedAt": completed_at,
        **report,
    }


def aligned_path(output_dir: Path) -> Path:
    return Path(output_dir) / ALIGNED_FILENAME
