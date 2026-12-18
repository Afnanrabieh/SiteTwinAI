"""Assemble the record of one whole-pipeline analysis run.

A run is preprocessing, then registration, then deviation detection, over the two clouds
a project uploaded. Each of those three already has its own service adapter and its own
endpoint; this module adds no processing of its own and imports none of them. What it
does is bookkeeping: generate the run id, note when each stage started and finished,
collect the files the stages wrote, and restate their measurements as the handful of
headline figures the project page and the dashboard show.

Every figure in :func:`metrics` is read from the deviation summary or the registration
result. The only arithmetic is a unit conversion from metres to millimetres and one
maximum over a list the deviation module itself classified. There is no accuracy figure,
because a real scan has no known correct transformation to compare against.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

#: The region types the deviation module reports as construction deviations. Objects
#: standing in the room and surfaces the scan never saw are deliberately excluded: an
#: office chair is not a deviation, and an unobserved wall may be occlusion.
STRUCTURAL_REGION_TYPES = ("extra_or_displaced", "recessed_or_missing_material")

#: The three stages a run performs, in the order they depend on each other.
STAGE_ORDER = ("preprocessing", "registration", "deviation")

#: Metres to millimetres. Rounded only far enough to keep binary-float noise such as
#: 50.000000000000007 out of the stored document; the value itself is unchanged.
_MM_DIGITS = 6


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_run_id() -> str:
    """A run id that is also a valid Firestore document id."""
    return uuid4().hex


def _mm(metres: float | None) -> float | None:
    return None if metres is None else round(metres * 1000, _MM_DIGITS)


def stage_outcome(
    stage: str,
    *,
    started_at: str,
    status: str,
    seconds: float | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """One line of the run's own history, for a stage that finished or did not."""
    return {
        "stage": stage,
        "status": status,
        "startedAt": started_at,
        "completedAt": now() if status != "skipped" else None,
        "seconds": seconds,
        "error": error,
    }


def start_record(run_id: str, dataset_id: str, project_id: str, started_at: str) -> dict[str, Any]:
    """The run as it looks the moment it starts: in flight, with nothing measured yet."""
    return {
        "runId": run_id,
        "datasetId": dataset_id,
        "projectId": project_id,
        "status": "running",
        "startedAt": started_at,
        "completedAt": None,
        "totalSeconds": None,
        "stages": [],
        "failedStage": None,
        "error": None,
        "preprocessing": None,
        "registration": None,
        "deviation": None,
        "metrics": None,
        "artifacts": [],
        "firebase": None,
    }


def max_structural_deviation_mm(regions: list[dict[str, Any]]) -> float | None:
    """The largest structural deviation the run found, in millimetres.

    None when the run classified no region as a structural deviation. The largest of
    nothing is not zero, and reporting it as zero would read as a perfect build.
    """
    structural = [
        region["maxAbsDeviationM"]
        for region in regions
        if region.get("type") in STRUCTURAL_REGION_TYPES
    ]
    return _mm(max(structural)) if structural else None


def metrics(deviation: dict[str, Any], registration: dict[str, Any]) -> dict[str, Any]:
    """Restate what the two stages measured as the figures the UI shows."""
    summary = deviation["summary"]
    after = registration["after"]
    return {
        "toleranceM": summary["thresholdM"],
        "withinTolerancePercent": summary["withinTolerancePercent"],
        "structuralDeviationPercent": summary["structuralDeviationPercent"],
        "meanDeviationMm": _mm(summary["meanAbsDeviationM"]),
        "medianDeviationMm": _mm(summary["medianAbsDeviationM"]),
        "p95DeviationMm": _mm(summary["p95AbsDeviationM"]),
        "maxDeviationMm": max_structural_deviation_mm(deviation["regions"]),
        "deviatingRegions": summary["deviatingRegions"],
        "objectRegions": summary["objectRegions"],
        "notObservedRegions": summary["notObservedRegions"],
        "scanPointsAnalyzed": summary["scanPointsAnalyzed"],
        "designPoints": summary["designPoints"],
        "pointsCompared": summary["scanPointsAnalyzed"] + summary["designPoints"],
        "registrationMethod": registration["method"],
        "registrationFitnessBefore": registration["before"]["fitness"],
        "registrationFitnessAfter": after["fitness"],
        "registrationRmseMm": _mm(after["inlierRmse"]),
        "registrationImproved": registration["verdict"]["improved"],
    }


def artifact_files(
    registration: dict[str, Any] | None,
    deviation: dict[str, Any] | None,
    resolve: Any,
) -> tuple[list[dict[str, Any]], dict[str, Path]]:
    """The files this run wrote: a reference for the record, and the path for upload.

    ``resolve`` turns a stored filename into the path it occupies in the dataset
    workspace, or None when the file is no longer there. Point clouds, heatmaps and
    cluster tables stay on that disk; only the reference goes into the run document, so
    nothing large is ever written to Firestore.
    """
    wanted: list[tuple[str, str, str | None]] = []
    if registration:
        wanted += [
            ("alignedCloud", "registration", registration.get("alignedFile")),
            ("transformation", "registration", registration.get("transformationFile")),
        ]
    if deviation:
        wanted += [
            ("report", "deviation", deviation.get("reportFile")),
            ("clusters", "deviation", deviation.get("clustersFile")),
            ("heatmap", "deviation", deviation.get("heatmapFile")),
        ]

    references: list[dict[str, Any]] = []
    paths: dict[str, Path] = {}
    for name, stage, filename in wanted:
        if not filename:
            continue
        path = resolve(filename)
        if path is None:
            continue
        references.append(
            {
                "name": name,
                "filename": Path(filename).name,
                "sizeBytes": path.stat().st_size,
                "stage": stage,
            }
        )
        paths[name] = path
    return references, paths


def completed_record(
    record: dict[str, Any],
    *,
    preprocessing: dict[str, Any],
    registration: dict[str, Any],
    deviation: dict[str, Any],
    references: list[dict[str, Any]],
) -> dict[str, Any]:
    """The run as it looks once all three stages have reported."""
    completed_at = now()
    return {
        **record,
        "status": "completed",
        "completedAt": completed_at,
        "totalSeconds": round(
            preprocessing["totalSeconds"] + registration["totalSeconds"] + deviation["totalSeconds"],
            3,
        ),
        "preprocessing": preprocessing,
        "registration": registration,
        "deviation": deviation,
        "metrics": metrics(deviation, registration),
        "artifacts": references,
    }


def failed_record(record: dict[str, Any], *, stage: str, error: str) -> dict[str, Any]:
    """The run as it looks when a stage raised.

    The stages that did finish keep their results in the record, because what they
    measured is still true; the run as a whole is not a result.
    """
    return {
        **record,
        "status": "failed",
        "completedAt": now(),
        "failedStage": stage,
        "error": error,
        "metrics": None,
    }
