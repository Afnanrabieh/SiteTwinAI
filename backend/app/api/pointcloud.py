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

import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Header, HTTPException, Path as PathParam, Query, UploadFile
from fastapi.responses import FileResponse

from app.api.auth import session_user_id
from app.schemas.models import (
    DatasetInputs,
    DatasetState,
    DeviationRequest,
    DeviationResult,
    PreprocessingRequest,
    PreprocessingResult,
    RegistrationRequest,
    RegistrationResult,
)
from app.services import dataset_storage as storage
from app.services import deviation_detection, firebase_sync, preprocessing, registration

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
) -> dict:
    """Attach the outcome of publishing this run to Firebase. Never fails the run."""
    summary["firebase"] = firebase_sync.sync_run(
        user_id=session_user_id(authorization),
        project_id=project_id or dataset_id,
        dataset_id=dataset_id,
        stage=stage,
        record=summary,
        artifacts=artifacts,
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
    dataset_id = _checked_id(dataset_id)
    options = payload or PreprocessingRequest()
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
    dataset_id = _checked_id(dataset_id)
    options = payload or RegistrationRequest()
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
    summary = _publish("registration", authorization, options.projectId, dataset_id, summary, artifacts)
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
    dataset_id = _checked_id(dataset_id)
    options = payload or DeviationRequest()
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
    artifacts = {
        name: path
        for name, path in {
            "report": storage.output_file(dataset_id, summary["reportFile"]),
            "clusters": storage.output_file(dataset_id, summary["clustersFile"]),
            "heatmap": (
                storage.output_file(dataset_id, summary["heatmapFile"])
                if summary["heatmapFile"]
                else None
            ),
        }.items()
        if path is not None
    }
    summary = _publish("deviation", authorization, options.projectId, dataset_id, summary, artifacts)
    storage.record_deviation(dataset_id, summary)
    return DeviationResult(**summary)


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
