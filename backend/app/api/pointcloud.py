"""Point-cloud pipeline endpoints: stored inputs, real runs, viewer bytes, run history.

Each stage of the pipeline has its own service module, and each of those calls a
student's validated Open3D code rather than reimplementing it:

* ``app.services.preprocessing`` - downsampling and outlier removal (Student 1)
* ``app.services.registration`` - FPFH, RANSAC and ICP alignment (Student 2)
* ``app.services.deviation_detection`` - signed distances and clustering (Student 3)

Nothing here invents a measurement: an endpoint either returns what one of those modules
reported or returns the error it raised. A stage that has not run is reported as absent
rather than estimated, and a stage whose inputs changed is dropped rather than shown
beside clouds it no longer describes.

A completed run is also published to the signed-in user's Firebase project through
``app.services.firebase_sync``. That publishing is optional: when it is not configured,
or the request carries no session, the run still returns its measurements and says in
its ``firebase`` status why nothing was stored.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Header, HTTPException, Path as PathParam, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.api.auth import session_user_id
from app.schemas.models import (
    AnalysisRequest,
    AnalysisRun,
    DatasetInputs,
    DatasetState,
    DeviationRequest,
    DeviationResult,
    PreprocessingRequest,
    PreprocessingResult,
    RegistrationRequest,
    RegistrationResult,
)
from app.services import analysis_runs
from app.services import dataset_storage as storage
from app.services import deviation_detection, firebase_sync, preprocessing, registration, run_archive
from app.services.reporting import generate_report

router = APIRouter(prefix="/pointcloud", tags=["point cloud"])

DatasetId = PathParam(
    description="Workspace identifier; letters, digits, dot, dash or underscore.",
    min_length=1,
    max_length=64,
)


def viewer_max_points() -> int:
    try:
        return max(1, int(os.getenv("SITETWIN_VIEWER_MAX_POINTS", "3000000")))
    except ValueError:
        return 3_000_000


def _checked_id(dataset_id: str) -> str:
    try:
        return storage.safe_id(dataset_id)
    except storage.StorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _state(dataset_id: str) -> DatasetState:
    metadata = storage.read_metadata(dataset_id)
    inputs = {
        kind: storage.input_entry(dataset_id, kind) for kind in storage.KINDS
    }
    ready = all(entry is not None and entry["valid"] for entry in inputs.values())
    result = metadata.get("preprocessing")
    aligned = metadata.get("registration")
    deviation = metadata.get("deviation")
    return DatasetState(
        datasetId=dataset_id,
        moduleAvailable=preprocessing.available(),
        registrationAvailable=registration.available(),
        registrationMethods=registration.methods_available(),
        deviationAvailable=deviation_detection.available(),
        inputs=DatasetInputs(design=inputs["design"], asBuilt=inputs["as-built"]),
        ready=ready,
        preprocessing=PreprocessingResult(**result) if result else None,
        registration=RegistrationResult(**aligned) if aligned else None,
        deviation=DeviationResult(**deviation) if deviation else None,
    )


def _describe(dataset_id: str, kind: str, path: Path, filename: str, size: int, source: str) -> dict:
    """Record one stored input together with what decoding it actually showed."""
    entry = {
        "kind": kind,
        "filename": filename,
        "storedName": path.name,
        "sizeBytes": size,
        "storedAt": storage.now(),
        "source": source,
        "valid": False,
        "pointCount": None,
        "bounds": None,
        "hasColors": None,
        "hasNormals": None,
        "error": None,
    }
    try:
        entry.update(preprocessing.inspect_cloud(path))
        entry["valid"] = True
    except preprocessing.PreprocessingUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - the module reports input problems as errors
        if not isinstance(exc, preprocessing.input_error()):
            raise
        # The module prefixes its message with the server-side path; show the file instead.
        entry["error"] = str(exc).replace(str(path), filename)
    return storage.record_input(dataset_id, kind, entry)


def _require_preprocessing(dataset_id: str) -> dict:
    """The stored preprocessing run, or an explanation of what to do first."""
    result = storage.read_metadata(dataset_id).get("preprocessing")
    if not result:
        raise HTTPException(
            status_code=409,
            detail=(
                "Alignment runs on the preprocessed clouds, and preprocessing has not "
                "completed for this dataset. Run preprocessing first."
            ),
        )
    return result


def _processed_cloud(dataset_id: str, result: dict, kind: str) -> Path:
    """The file a completed preprocessing run wrote for one cloud."""
    match = next((item for item in result["datasets"] if item["kind"] == kind), None)
    if match is None:
        raise HTTPException(status_code=409, detail=f"The last run produced no processed {kind} cloud.")
    path = storage.output_file(dataset_id, match["processedFile"])
    if path is None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The processed {kind} cloud is no longer on disk. Run preprocessing again."
            ),
        )
    return path


def _require_registration(dataset_id: str) -> dict:
    record = storage.read_metadata(dataset_id).get("registration")
    if not record:
        raise HTTPException(
            status_code=409,
            detail=(
                "Deviation detection compares the aligned scan with the design, and no "
                "registration run has completed for this dataset. Run registration first."
            ),
        )
    return record


def _publish(
    stage: str,
    authorization: str | None,
    project_id: str | None,
    dataset_id: str,
    summary: dict,
    artifacts: dict[str, Path],
    *,
    publish: bool = True,
    document_id: str | None = None,
) -> dict:
    """Attach the outcome of publishing this run to Firebase. Never fails the run.

    ``publish=False`` is for a stage run as part of a whole-pipeline analysis, which
    publishes itself as one document. The status is then left null, which says that this
    stage was not published on its own -- not that publishing was unavailable.
    """
    if not publish:
        summary["firebase"] = None
        return summary
    summary["firebase"] = firebase_sync.sync_run(
        user_id=session_user_id(authorization),
        project_id=project_id or dataset_id,
        dataset_id=dataset_id,
        stage=stage,
        record=summary,
        artifacts=artifacts,
        document_id=document_id,
    )
    return summary


@router.get("/{dataset_id}", response_model=DatasetState)
def get_dataset(dataset_id: str = DatasetId) -> DatasetState:
    return _state(_checked_id(dataset_id))


@router.delete("/{dataset_id}", response_model=DatasetState)
def clear_dataset(dataset_id: str = DatasetId) -> DatasetState:
    dataset_id = _checked_id(dataset_id)
    storage.clear(dataset_id)
    return _state(dataset_id)


@router.post("/{dataset_id}/inputs/sample", response_model=DatasetState, status_code=201)
def load_sample(dataset_id: str = DatasetId) -> DatasetState:
    """Copy the bundled synthetic design.ply and as_built.ply into this workspace."""
    dataset_id = _checked_id(dataset_id)
    try:
        for kind in storage.KINDS:
            source = preprocessing.sample_path(kind)
            target = storage.stored_path(dataset_id, kind, source.suffix)
            size = storage.copy_file(source, target)
            _describe(dataset_id, kind, target, source.name, size, "sample")
    except preprocessing.PreprocessingUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _state(dataset_id)


@router.post("/{dataset_id}/inputs/{kind}", response_model=DatasetState, status_code=201)
async def upload_input(
    kind: Literal["design", "as-built"],
    dataset_id: str = DatasetId,
    file: UploadFile = File(...),
) -> DatasetState:
    dataset_id = _checked_id(dataset_id)
    filename = storage.display_name(file.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in preprocessing.SUPPORTED_SUFFIXES:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported point-cloud format {suffix or '(none)'}; upload "
                f"{' or '.join(preprocessing.SUPPORTED_SUFFIXES)}."
            ),
        )
    target = storage.stored_path(dataset_id, kind, suffix)
    await file.seek(0)
    try:
        size = storage.write_stream(target, file.file)
    except storage.StorageError as exc:
        # An empty file is not an oversized one: it is an unprocessable upload, and
        # saying "too large" about zero bytes would send the user looking for the
        # wrong problem. write_stream removes the partial file in both cases.
        status = 413 if "exceeds" in str(exc) else 422
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    _describe(dataset_id, kind, target, filename, size, "upload")
    return _state(dataset_id)


@router.get("/{dataset_id}/preprocessing", response_model=PreprocessingResult)
def get_preprocessing(dataset_id: str = DatasetId) -> PreprocessingResult:
    dataset_id = _checked_id(dataset_id)
    result = storage.read_metadata(dataset_id).get("preprocessing")
    if not result:
        raise HTTPException(
            status_code=404,
            detail="No preprocessing run has completed for this dataset.",
        )
    return PreprocessingResult(**result)


@router.post("/{dataset_id}/preprocessing", response_model=PreprocessingResult)
def run_preprocessing(
    payload: PreprocessingRequest | None = None,
    dataset_id: str = DatasetId,
) -> PreprocessingResult:
    """Run voxel downsampling and statistical outlier removal on the stored pair."""
    return _preprocessing(_checked_id(dataset_id), payload or PreprocessingRequest())


def _preprocessing(dataset_id: str, options: PreprocessingRequest) -> PreprocessingResult:
    """The preprocessing run itself, so an analysis run and the endpoint share one path."""
    entries = {kind: storage.input_entry(dataset_id, kind) for kind in storage.KINDS}
    missing = [kind for kind, entry in entries.items() if entry is None]
    if missing:
        raise HTTPException(
            status_code=409,
            detail=f"Missing stored input for: {', '.join(missing)}. Load or upload both clouds first.",
        )
    unreadable = [kind for kind, entry in entries.items() if entry and not entry["valid"]]
    if unreadable:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The stored {', '.join(unreadable)} input could not be decoded: "
                f"{entries[unreadable[0]]['error']}. Replace the file and try again."
            ),
        )
    design = storage.input_file(dataset_id, "design")
    as_built = storage.input_file(dataset_id, "as-built")
    assert design is not None and as_built is not None

    storage.record_preprocessing(dataset_id, None)
    try:
        report = preprocessing.run(
            design,
            as_built,
            storage.output_dir(dataset_id),
            voxel_size=options.voxelSize,
            nb_neighbors=options.nbNeighbors,
            std_ratio=options.stdRatio,
            design_unit=options.designUnit,
            as_built_unit=options.asBuiltUnit,
            output_unit=options.outputUnit,
        )
    except preprocessing.PreprocessingUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surface the module's own input diagnosis
        if isinstance(exc, preprocessing.input_error()):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        raise HTTPException(
            status_code=500, detail=f"Preprocessing failed: {exc}"
        ) from exc

    summary = preprocessing.summarize(report, dataset_id, storage.now())
    # The pipeline keeps only the final cloud; re-run its voxel stage so the page can
    # draw the intermediate too. A failure here leaves that stage marked unavailable.
    summary = preprocessing.attach_voxel_stage(
        summary, {"design": design, "as-built": as_built}, storage.output_dir(dataset_id)
    )
    storage.record_preprocessing(dataset_id, summary)
    return PreprocessingResult(**summary)


@router.get("/{dataset_id}/clouds/{kind}")
def get_cloud(
    kind: Literal["design", "as-built"],
    dataset_id: str = DatasetId,
    stage: Literal["input", "downsampled", "processed", "aligned"] = Query(default="input"),
) -> FileResponse:
    """Return one stored cloud as PLY so the browser viewer can draw it.

    ``input`` is the stored file as uploaded, ``downsampled`` the cloud after voxel
    downsampling only, and ``processed`` the pipeline's final cloud after outlier
    removal as well. ``aligned`` is the pair as registration left them: the scan moved
    into the design's coordinate frame, and the design unchanged, because registration
    holds it fixed and moves only the scan.
    """
    dataset_id = _checked_id(dataset_id)
    if stage == "aligned":
        record = _require_registration(dataset_id)
        if kind == "as-built":
            filename, points = record["alignedFile"], record["source"]["points"]
        else:
            # The design is the fixed cloud, so its aligned state is its processed state.
            filename, points = record["target"]["file"], record["target"]["points"]
        resolved = storage.output_file(dataset_id, filename)
        if resolved is None:
            raise HTTPException(
                status_code=404,
                detail=f"{filename} is no longer on disk; run registration again.",
            )
        source = resolved
    elif stage == "input":
        entry = storage.input_entry(dataset_id, kind)
        if entry is None:
            raise HTTPException(status_code=404, detail=f"No stored {kind} input for this dataset.")
        if not entry["valid"]:
            raise HTTPException(status_code=422, detail=entry["error"] or "Stored input is not readable.")
        source = storage.input_dir(dataset_id) / entry["storedName"]
        points = entry["pointCount"] or 0
    else:
        result = storage.read_metadata(dataset_id).get("preprocessing")
        if not result:
            raise HTTPException(
                status_code=404,
                detail="No preprocessing output exists yet; run preprocessing first.",
            )
        match = next((item for item in result["datasets"] if item["kind"] == kind), None)
        if match is None:
            raise HTTPException(status_code=404, detail=f"No processed {kind} cloud in the last run.")
        if stage == "downsampled":
            filename = match.get("downsampledFile")
            if not filename:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        "The voxel-only cloud is not available for this run. Its measured "
                        "point count is still reported; run preprocessing again to retry it."
                    ),
                )
            points = match["downsampledPoints"]
        else:
            filename = match["processedFile"]
            points = match["finalPoints"]
        source = storage.output_dir(dataset_id) / Path(filename).name
        if not source.is_file():
            raise HTTPException(status_code=404, detail="Processed file is no longer on disk; run preprocessing again.")

    limit = viewer_max_points()
    if points > limit:
        raise HTTPException(
            status_code=413,
            detail=(
                f"This cloud has {points:,} points, above the {limit:,}-point viewer limit. "
                "Run preprocessing with a larger voxel size and view the processed stage."
            ),
        )

    served = source
    if source.suffix.lower() != ".ply":
        served = storage.view_dir(dataset_id) / f"{source.stem}.ply"
        if not served.is_file():
            served.parent.mkdir(parents=True, exist_ok=True)
            try:
                preprocessing.convert_to_ply(source, served)
            except preprocessing.PreprocessingUnavailable as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            except Exception as exc:  # noqa: BLE001
                if isinstance(exc, preprocessing.input_error()):
                    raise HTTPException(status_code=422, detail=str(exc)) from exc
                raise
    return FileResponse(
        served,
        media_type="application/octet-stream",
        filename=served.name,
        headers={"Cache-Control": "no-store", "X-Point-Count": str(points)},
    )


# --- Stage 3: registration ----------------------------------------------------------


@router.get("/{dataset_id}/registration", response_model=RegistrationResult)
def get_registration(dataset_id: str = DatasetId) -> RegistrationResult:
    dataset_id = _checked_id(dataset_id)
    record = storage.read_metadata(dataset_id).get("registration")
    if not record:
        raise HTTPException(
            status_code=404, detail="No registration run has completed for this dataset."
        )
    return RegistrationResult(**record)


@router.post("/{dataset_id}/registration", response_model=RegistrationResult)
def run_registration(
    payload: RegistrationRequest | None = None,
    dataset_id: str = DatasetId,
    authorization: str | None = Header(default=None),
) -> RegistrationResult:
    """Align the preprocessed scan onto the preprocessed design model.

    The scan is the cloud that moves; the design is held fixed. Two methods are
    available: ``gravity`` tries the four yaw candidates and refines each with
    multi-scale ICP, and ``fpfh`` uses feature matching with global RANSAC. Both report
    fitness and inlier RMSE before and after alignment, scored the same way within a
    run, so a result that fits worse than no alignment is visible rather than hidden.
    """
    return _registration(_checked_id(dataset_id), payload or RegistrationRequest(), authorization)


def _registration(
    dataset_id: str,
    options: RegistrationRequest,
    authorization: str | None,
    *,
    publish: bool = True,
) -> RegistrationResult:
    """The registration run itself, so an analysis run and the endpoint share one path."""
    if not registration.available(options.method):
        raise HTTPException(
            status_code=503,
            detail=(
                f"The API cannot import the {options.method} registration module. Install "
                "its dependencies (open3d, numpy, scipy) in the environment running FastAPI."
            ),
        )
    preprocessed = _require_preprocessing(dataset_id)
    design = _processed_cloud(dataset_id, preprocessed, "design")
    as_built = _processed_cloud(dataset_id, preprocessed, "as-built")

    storage.record_registration(dataset_id, None)
    try:
        report = registration.run(
            design,
            as_built,
            storage.output_dir(dataset_id),
            method=options.method,
            voxel_size=options.voxelSize,
            ransac_distance=options.ransacDistance,
            icp_distance=options.icpDistance,
            evaluation_distance=options.evaluationDistance,
            coarse_voxel=options.coarseVoxel,
            wall_offset_degrees=options.wallOffsetDegrees,
            ambiguous_margin=options.ambiguousMargin,
        )
    except registration.RegistrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surface the module's own diagnosis
        if isinstance(exc, registration.input_error()):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        raise HTTPException(status_code=500, detail=f"Registration failed: {exc}") from exc

    summary = registration.summarize(report, dataset_id, storage.now())
    artifacts = {
        name: path
        for name, path in {
            "alignedCloud": storage.output_file(dataset_id, summary["alignedFile"]),
            "transformation": storage.output_file(dataset_id, summary["transformationFile"]),
        }.items()
        if path is not None
    }
    summary = _publish(
        "registration", authorization, options.projectId, dataset_id, summary, artifacts, publish=publish
    )
    storage.record_registration(dataset_id, summary)
    return RegistrationResult(**summary)


# --- Stage 4: deviation detection ----------------------------------------------------


@router.get("/{dataset_id}/deviation", response_model=DeviationResult)
def get_deviation(dataset_id: str = DatasetId) -> DeviationResult:
    dataset_id = _checked_id(dataset_id)
    record = storage.read_metadata(dataset_id).get("deviation")
    if not record:
        raise HTTPException(
            status_code=404, detail="No deviation run has completed for this dataset."
        )
    return DeviationResult(**record)


@router.post("/{dataset_id}/deviation", response_model=DeviationResult)
def run_deviation(
    payload: DeviationRequest | None = None,
    dataset_id: str = DatasetId,
    authorization: str | None = Header(default=None),
) -> DeviationResult:
    """Compare the aligned scan with the design and report the regions that differ.

    Each region carries the module's own measurement and description. Regions the scan
    never observed are reported separately from regions that deviate, because an unseen
    surface may be occlusion rather than missing construction.
    """
    return _deviation(_checked_id(dataset_id), payload or DeviationRequest(), authorization)


def _deviation(
    dataset_id: str,
    options: DeviationRequest,
    authorization: str | None,
    *,
    publish: bool = True,
) -> DeviationResult:
    """The deviation run itself, so an analysis run and the endpoint share one path."""
    if not deviation_detection.available():
        raise HTTPException(
            status_code=503,
            detail=(
                "The API cannot import the deviation module. Install its dependencies "
                "(open3d, numpy, scipy, plotly) in the environment that runs FastAPI."
            ),
        )
    record = _require_registration(dataset_id)
    design = storage.output_file(dataset_id, record["target"]["file"])
    aligned = storage.output_file(dataset_id, record["alignedFile"])
    if design is None or aligned is None:
        raise HTTPException(
            status_code=409,
            detail="The aligned clouds are no longer on disk. Run registration again.",
        )

    storage.record_deviation(dataset_id, None)
    try:
        report = deviation_detection.run(
            design,
            aligned,
            storage.output_dir(dataset_id),
            threshold=options.threshold,
            object_distance=options.objectDistance,
            missing_distance=options.missingDistance,
            voxel=options.voxelSize,
            eps=options.eps,
            min_points=options.minPoints,
            min_region_points=options.minRegionPoints,
            heatmap_vmax=options.heatmapVmax,
        )
    except deviation_detection.DeviationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - surface the module's own diagnosis
        if isinstance(exc, deviation_detection.input_error()):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        raise HTTPException(status_code=500, detail=f"Deviation detection failed: {exc}") from exc

    summary = deviation_detection.summarize(report, dataset_id, storage.now())
    summary["runId"] = analysis_runs.new_run_id()
    artifacts = {name: path for name, path in _deviation_files(dataset_id, summary).items() if path is not None}
    summary = _publish(
        "deviation", authorization, options.projectId, dataset_id, summary, artifacts,
        publish=publish, document_id=summary["runId"],
    )
    storage.record_deviation(dataset_id, summary)
    if publish:
        # A stage run on its own is a run of its own; inside an analysis, the analysis
        # archives itself once, under its own id, when it completes.
        run_archive.archive(
            dataset_id,
            summary["runId"],
            _snapshot("deviation", dataset_id, options.projectId or dataset_id, summary["completedAt"], summary),
            _deviation_files(dataset_id, summary),
        )
    return DeviationResult(**summary)


_DEVIATION_FILE_KEYS = (
    ("report", "reportFile"),
    ("clusters", "clustersFile"),
    ("heatmap", "heatmapFile"),
    ("heatmapCloud", "heatmapCloudFile"),
    ("heatmapImage", "heatmapImageFile"),
)


def _deviation_files(dataset_id: str, deviation: dict) -> dict[str, Path | None]:
    """The files one deviation record names, as they are on disk now."""
    return {
        role: storage.output_file(dataset_id, deviation[key]) if deviation.get(key) else None
        for role, key in _DEVIATION_FILE_KEYS
    }


def _snapshot(
    kind: str,
    dataset_id: str,
    project_id: str,
    completed_at: str,
    deviation: dict,
    *,
    registration: dict | None = None,
    preprocessing_record: dict | None = None,
    extra: dict | None = None,
) -> dict:
    """What a run was measured on, kept with its files: the deviation record and the
    registration and preprocessing records that produced the clouds it compared."""
    meta = storage.read_metadata(dataset_id)
    return {
        "kind": kind,
        "projectId": project_id,
        "completedAt": completed_at,
        "deviation": deviation,
        "registration": registration if registration is not None else meta.get("registration"),
        "preprocessing": preprocessing_record if preprocessing_record is not None else meta.get("preprocessing"),
        "inputs": meta.get("inputs", {}),
        **(extra or {}),
    }


def _deviation_artifact(dataset_id: str, key: str, missing: str) -> Path:
    record = storage.read_metadata(dataset_id).get("deviation")
    if not record:
        raise HTTPException(status_code=404, detail="No deviation run has completed for this dataset.")
    filename = record.get(key)
    if not filename:
        raise HTTPException(status_code=404, detail=missing)
    path = storage.output_file(dataset_id, filename)
    if path is None:
        raise HTTPException(
            status_code=404, detail=f"{filename} is no longer on disk; run deviation detection again."
        )
    return path


@router.get("/{dataset_id}/deviation/heatmap")
def get_deviation_heatmap(dataset_id: str = DatasetId) -> FileResponse:
    """The module's interactive deviation heatmap, as a self-contained HTML page."""
    dataset_id = _checked_id(dataset_id)
    path = _deviation_artifact(
        dataset_id,
        "heatmapFile",
        "The heatmap could not be written for this run; its measurements are still available.",
    )
    return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/{dataset_id}/deviation/clusters")
def get_deviation_clusters(dataset_id: str = DatasetId) -> FileResponse:
    """The region table as CSV, exactly as the module wrote it."""
    dataset_id = _checked_id(dataset_id)
    path = _deviation_artifact(dataset_id, "clustersFile", "This run wrote no cluster table.")
    return FileResponse(path, media_type="text/csv", filename=path.name)


# --- A whole-pipeline analysis run --------------------------------------------------
#
# The three endpoints above each run one stage and are what the workspace pages use. A
# project page needs one button instead, so this runs all three in order over the clouds
# the project uploaded, and keeps a single record of what happened. It calls the stage
# endpoints above rather than the processing modules, so there is exactly one place where
# each stage is run, validated and recorded.
#
# A stage that raises does not raise out of here. The run is recorded as failed, with the
# stage that stopped it and the module's own message, and returned with that status: the
# request to start an analysis succeeded, the analysis did not, and those are different
# things. The stages that did finish keep their results, and the last run that completed
# keeps its figures in Firebase.

#: A run holds a lock on its dataset while it is in flight. If the server is killed
#: mid-run the lock would otherwise never be released, so one older than this is treated
#: as abandoned rather than leaving the project permanently unable to start an analysis.
ANALYSIS_STALE_SECONDS = 6 * 60 * 60


def _run_is_in_flight(record: dict | None) -> bool:
    if not record or record.get("status") != "running":
        return False
    try:
        started = datetime.fromisoformat(str(record["startedAt"]))
    except (KeyError, TypeError, ValueError):
        return False
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - started).total_seconds() < ANALYSIS_STALE_SECONDS


@router.get("/{dataset_id}/analysis", response_model=AnalysisRun)
def get_analysis(dataset_id: str = DatasetId) -> AnalysisRun:
    """The latest whole-pipeline run for this dataset, in whatever state it ended."""
    dataset_id = _checked_id(dataset_id)
    record = storage.read_analysis(dataset_id)
    if not record:
        raise HTTPException(
            status_code=404, detail="No analysis has been started for this dataset."
        )
    return AnalysisRun(**record)


@router.post("/{dataset_id}/analysis", response_model=AnalysisRun)
def run_analysis(
    payload: AnalysisRequest | None = None,
    dataset_id: str = DatasetId,
    authorization: str | None = Header(default=None),
) -> AnalysisRun:
    """Run preprocessing, registration and deviation detection over the stored pair."""
    dataset_id = _checked_id(dataset_id)
    options = payload or AnalysisRequest()
    project_id = options.projectId or dataset_id

    if _run_is_in_flight(storage.read_analysis(dataset_id)):
        raise HTTPException(
            status_code=409,
            detail=(
                "An analysis is already running for this project. Wait for it to finish "
                "before starting another."
            ),
        )

    # An invalid token is rejected here, before anything runs, rather than producing a
    # run that cannot be attributed to anyone.
    user_id = session_user_id(authorization)

    run_id = analysis_runs.new_run_id()
    started_at = analysis_runs.now()
    record = analysis_runs.start_record(run_id, dataset_id, project_id, started_at)
    record["firebase"] = firebase_sync.start_analysis(
        user_id=user_id,
        project_id=project_id,
        dataset_id=dataset_id,
        run_id=run_id,
        started_at=started_at,
    )
    storage.record_analysis(dataset_id, record)

    def fail(stage: str, detail: str, stage_started: str) -> AnalysisRun:
        failed = analysis_runs.failed_record(record, stage=stage, error=detail)
        failed["stages"] = [
            *record["stages"],
            analysis_runs.stage_outcome(stage, started_at=stage_started, status="failed", error=detail),
        ]
        failed["firebase"] = firebase_sync.finish_analysis(
            user_id=user_id,
            project_id=project_id,
            dataset_id=dataset_id,
            run_id=run_id,
            record=failed,
        )
        storage.record_analysis(dataset_id, failed)
        return AnalysisRun(**failed)

    # Each stage is the endpoint above, called with no authorization header on purpose:
    # the run publishes itself as one document, so the stages do not each publish their
    # own copy of the same measurements.
    stage_started = analysis_runs.now()
    try:
        preprocessed = _preprocessing(dataset_id, options.preprocessing)
    except HTTPException:
        # A missing or unreadable input is a precondition, not a failed analysis: there
        # is nothing to measure, so the run is removed rather than recorded as a result.
        storage.record_analysis(dataset_id, None)
        raise
    record["preprocessing"] = preprocessed.model_dump()
    record["stages"].append(
        analysis_runs.stage_outcome(
            "preprocessing",
            started_at=stage_started,
            status="completed",
            seconds=preprocessed.totalSeconds,
        )
    )

    stage_started = analysis_runs.now()
    try:
        aligned = _registration(dataset_id, options.registration, authorization, publish=False)
    except HTTPException as exc:
        return fail("registration", str(exc.detail), stage_started)
    record["registration"] = aligned.model_dump()
    record["stages"].append(
        analysis_runs.stage_outcome(
            "registration", started_at=stage_started, status="completed", seconds=aligned.totalSeconds
        )
    )

    stage_started = analysis_runs.now()
    try:
        deviation = _deviation(dataset_id, options.deviation, authorization, publish=False)
    except HTTPException as exc:
        return fail("deviation", str(exc.detail), stage_started)
    record["deviation"] = deviation.model_dump()
    record["stages"].append(
        analysis_runs.stage_outcome(
            "deviation", started_at=stage_started, status="completed", seconds=deviation.totalSeconds
        )
    )

    references, artifact_paths = analysis_runs.artifact_files(
        record["registration"],
        record["deviation"],
        lambda filename: storage.output_file(dataset_id, filename),
    )
    completed = analysis_runs.completed_record(
        record,
        preprocessing=record["preprocessing"],
        registration=record["registration"],
        deviation=record["deviation"],
        references=references,
    )
    completed["firebase"] = firebase_sync.finish_analysis(
        user_id=user_id,
        project_id=project_id,
        dataset_id=dataset_id,
        run_id=run_id,
        record=completed,
        artifacts=artifact_paths,
    )
    storage.record_analysis(dataset_id, completed)
    run_archive.archive(
        dataset_id,
        run_id,
        _snapshot(
            "analysis", dataset_id, project_id, completed["completedAt"], completed["deviation"],
            registration=completed["registration"], preprocessing_record=completed["preprocessing"],
            extra={
                "startedAt": completed["startedAt"],
                "totalSeconds": completed["totalSeconds"],
                "stages": completed["stages"],
                "metrics": completed["metrics"],
            },
        ),
        _deviation_files(dataset_id, completed["deviation"]),
    )
    return AnalysisRun(**completed)


# --- Archived runs and their reports -------------------------------------------------
#
# A completed run's files are kept under its own id (see ``app.services.run_archive``),
# so the History page and a report can show that run's heatmap and figures even after
# later runs have replaced the workspace's output files.


class ReportProject(BaseModel):
    """The project details printed on a report. Metadata only: no measurement is read from here."""

    id: str | None = Field(default=None, max_length=128)
    name: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=64)
    client: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    level: str | None = Field(default=None, max_length=200)


class ReportRequest(BaseModel):
    project: ReportProject = Field(default_factory=ReportProject)


def _checked_run(run_id: str) -> str:
    try:
        return run_archive.safe_run_id(run_id)
    except run_archive.ArchiveError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _adopt(dataset_id: str, run_id: str, completed_at: str | None, project_id: str | None) -> dict:
    """Archive a run recorded before runs were archived, if its files are still the current ones.

    The run is matched by id (a whole-pipeline analysis) or by its completion time (a
    deviation stage run, whose Firestore id was generated by Firestore), and the dataset's
    current deviation record must be that run's. The heatmap cloud and image did not exist
    then, so the module is run again on the same files with the run's recorded parameters,
    and they are written only when its summary reproduces the recorded one exactly.
    """
    meta = storage.read_metadata(dataset_id)
    deviation = meta.get("deviation")
    analysis = meta.get("analysis")
    reason = (
        "This run's files are no longer on the server: a later run on this dataset replaced "
        "them, so its heatmap and report cannot be produced. Its measurements are still in Firestore."
    )
    if not deviation:
        raise HTTPException(status_code=404, detail=reason)

    snapshot: dict
    if (
        analysis
        and analysis.get("runId") == run_id
        and analysis.get("status") == "completed"
        and (analysis.get("deviation") or {}).get("completedAt") == deviation.get("completedAt")
    ):
        snapshot = _snapshot(
            "analysis", dataset_id, analysis.get("projectId") or project_id or dataset_id,
            analysis["completedAt"], deviation,
            registration=analysis.get("registration"), preprocessing_record=analysis.get("preprocessing"),
            extra={"startedAt": analysis.get("startedAt"), "totalSeconds": analysis.get("totalSeconds"),
                   "stages": analysis.get("stages"), "metrics": analysis.get("metrics")},
        )
    elif completed_at and deviation.get("completedAt") == completed_at and deviation.get("runId") in (None, run_id):
        snapshot = _snapshot("deviation", dataset_id, project_id or dataset_id, completed_at, deviation)
    else:
        raise HTTPException(status_code=404, detail=reason)

    registration_record = snapshot.get("registration") or {}
    if registration_record.get("alignedFile") != deviation.get("alignedFile"):
        raise HTTPException(status_code=404, detail=reason)
    files = _deviation_files(dataset_id, deviation)
    design = storage.output_file(dataset_id, deviation["designFile"])
    aligned = storage.output_file(dataset_id, deviation["alignedFile"])
    if files["report"] is None or design is None or aligned is None:
        raise HTTPException(status_code=404, detail=reason)

    snapshot["adopted"] = True
    if not deviation.get("heatmap"):
        # Runs of that age were drawn with the request default, 0.30 m, which is also the
        # scale the reproduced heatmap uses.
        snapshot["deviation"] = {**deviation, "heatmap": deviation_detection.legend_for(0.30)}
    record = run_archive.archive(dataset_id, run_id, snapshot, files)
    if not record["files"].get("heatmapCloud") or not record["files"].get("heatmapImage"):
        scratch = run_archive.run_dir(dataset_id, run_id) / "reproduced"
        try:
            written = deviation_detection.reproduce(design, aligned, deviation, scratch)
        except deviation_detection.ReproductionMismatch as exc:
            record["reproduction"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - the archived measurements stand without a picture
            record["reproduction"] = f"The heatmap could not be reproduced: {exc}"
        else:
            record = run_archive.add_files(dataset_id, run_id, written)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
    return record


def _run_view(dataset_id: str, record: dict) -> dict:
    """What the client needs about an archived run: its figures and what files it kept."""
    deviation = record.get("deviation") or {}
    registration_record = record.get("registration") or {}
    return {
        "runId": record["runId"],
        "datasetId": dataset_id,
        "projectId": record.get("projectId"),
        "kind": record.get("kind"),
        "completedAt": record.get("completedAt"),
        "adopted": bool(record.get("adopted")),
        "files": record.get("files", {}),
        "summary": deviation.get("summary"),
        "parameters": deviation.get("parameters"),
        "regions": deviation.get("regions", []),
        "heatmap": deviation.get("heatmap") or deviation_detection.legend_for(
            float((deviation.get("heatmap") or {}).get("vmaxM") or 0.30)
        ),
        "registration": {
            "method": registration_record.get("method"),
            "before": registration_record.get("before"),
            "after": registration_record.get("after"),
            "verdict": registration_record.get("verdict"),
        } if registration_record else None,
        "reports": run_archive.list_reports(dataset_id, record["runId"]),
        "reproduction": record.get("reproduction"),
    }


@router.get("/{dataset_id}/runs")
def list_archived_runs(dataset_id: str = DatasetId) -> list[dict]:
    """Every archived run of this dataset with its saved reports, newest first."""
    return run_archive.list_runs(_checked_id(dataset_id))


@router.get("/{dataset_id}/runs/{run_id}")
def get_archived_run(
    run_id: str,
    dataset_id: str = DatasetId,
    completedAt: str | None = Query(default=None, max_length=64),
    projectId: str | None = Query(default=None, max_length=128),
) -> dict:
    """One archived run. A run recorded before archiving is adopted when it is still current."""
    dataset_id = _checked_id(dataset_id)
    run_id = _checked_run(run_id)
    record = run_archive.read(dataset_id, run_id)
    if record is None:
        record = _adopt(dataset_id, run_id, completedAt, projectId)
    return _run_view(dataset_id, record)


_FILE_TYPES = {
    "heatmapCloud": "application/octet-stream",
    "heatmapImage": "image/png",
    "heatmap": "text/html",
    "clusters": "text/csv",
    "report": "application/json",
}


@router.get("/{dataset_id}/runs/{run_id}/files/{role}")
def get_archived_file(
    run_id: str,
    role: Literal["heatmapCloud", "heatmapImage", "heatmap", "clusters", "report"],
    dataset_id: str = DatasetId,
) -> FileResponse:
    dataset_id = _checked_id(dataset_id)
    run_id = _checked_run(run_id)
    path = run_archive.file(dataset_id, run_id, role)
    if path is None:
        raise HTTPException(status_code=404, detail="This run did not keep that file.")
    return FileResponse(path, media_type=_FILE_TYPES[role], filename=path.name, headers={"Cache-Control": "no-store"})


@router.post("/{dataset_id}/runs/{run_id}/reports", status_code=201)
def create_report(run_id: str, payload: ReportRequest | None = None, dataset_id: str = DatasetId) -> dict:
    """Generate a new PDF report from one archived run. Earlier reports are kept."""
    dataset_id = _checked_id(dataset_id)
    run_id = _checked_run(run_id)
    record = run_archive.read(dataset_id, run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Open this run first; it has not been archived.")
    report_id, target = run_archive.new_report_path(dataset_id, run_id)
    generated_at = storage.now()
    project = (payload or ReportRequest()).project.model_dump()
    try:
        generate_report(
            record,
            project,
            heatmap_image=run_archive.file(dataset_id, run_id, "heatmapImage"),
            target=target,
            generated_at=generated_at,
            report_id=report_id,
        )
    except Exception as exc:  # noqa: BLE001
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"The report could not be generated: {exc}") from exc
    target.with_suffix(".json").write_text(
        json.dumps({"generatedAt": generated_at, "project": project}, indent=2), encoding="utf-8"
    )
    return next(item for item in run_archive.list_reports(dataset_id, run_id) if item["reportId"] == report_id)


@router.get("/{dataset_id}/runs/{run_id}/reports/{report_id}")
def get_report(run_id: str, report_id: str, dataset_id: str = DatasetId) -> FileResponse:
    dataset_id = _checked_id(dataset_id)
    run_id = _checked_run(run_id)
    try:
        path = run_archive.report_file(dataset_id, run_id, report_id)
    except run_archive.ArchiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if path is None:
        raise HTTPException(status_code=404, detail="No such report.")
    return FileResponse(
        path, media_type="application/pdf", filename=path.name,
        content_disposition_type="inline", headers={"Cache-Control": "no-store"},
    )
