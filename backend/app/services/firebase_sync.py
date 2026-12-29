"""Publish a completed pipeline run to the user's Firebase project.

A run produces two kinds of output: measured numbers, which belong in Firestore where
the web app can read them, and files — the aligned cloud, the deviation report, the
heatmap — which belong in Cloud Storage. This module writes both under the same user and
project path the web app already uses, ``users/{uid}/projects/{projectId}``, so a run
started on one machine is visible on another.

Publishing is optional. A run is a real result whether or not it reached Firebase, so
every failure here is caught and reported as a status beside the result rather than
raised: the endpoint still returns what the processing modules measured. The status says
plainly whether the run was stored and, when it was not, why.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LOG = logging.getLogger(__name__)

FIREBASE_PREFIX = "firebase:"
# Firestore caps one document at 1 MiB; a run with thousands of regions would exceed it.
MAX_STORED_REGIONS = 200
SIGNED_URL_DAYS = 7


def storage_bucket() -> str | None:
    """The Cloud Storage bucket to upload artifacts to, when one is configured."""
    name = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
    return name or None


def firebase_uid(user_id: str | None) -> str | None:
    """The Firebase uid behind a backend account id, if it has one.

    Accounts created through Firebase are stored as ``firebase:<uid>``. An account
    created directly against this backend has no Firebase identity, so its runs cannot
    be written under a Firestore path that Firebase's own rules will let it read back.
    """
    if not user_id or not user_id.startswith(FIREBASE_PREFIX):
        return None
    return user_id[len(FIREBASE_PREFIX):] or None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _skipped(reason: str) -> dict[str, Any]:
    return {
        "synced": False,
        "reason": reason,
        "documentPath": None,
        "artifacts": [],
        "syncedAt": None,
    }


def _trim(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Keep a run document inside Firestore's per-document limit."""
    regions = record.get("regions")
    if not isinstance(regions, list) or len(regions) <= MAX_STORED_REGIONS:
        return record, False
    return {**record, "regions": regions[:MAX_STORED_REGIONS]}, True


def without_matrix(summary: dict[str, Any]) -> dict[str, Any]:
    """A registration result Firestore will accept.

    Firestore refuses an array nested directly inside another array, and the 4x4
    transformation is exactly that: a list of four lists. The matrix is not lost -- the
    registration stage writes it to ``transformation.npy``, which the run references and
    uploads -- so what travels in the document is ``movement``, the rotation and
    translation it amounts to, which is what a reader of the document actually needs.
    """
    return {key: value for key, value in summary.items() if key != "transformation"}


def analysis_document(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """What a whole-pipeline run stores, trimmed to what a reader needs.

    The run as returned over HTTP carries all three stage results in full. Firestore gets
    a narrower copy on purpose: the headline metrics, the per-stage history, the deviation
    regions and the parameters they were measured with. The clouds, the per-cloud
    preprocessing tables and the transformation matrix stay where they already are, on the
    backend's disk and in Cloud Storage, referenced by name. That keeps one run inside
    Firestore's per-document limit and keeps nested arrays out of it.
    """
    deviation = record.get("deviation") if isinstance(record.get("deviation"), dict) else None
    regions = deviation.get("regions", []) if deviation else []
    truncated = len(regions) > MAX_STORED_REGIONS
    document = {
        "runId": record.get("runId"),
        "status": record.get("status"),
        "startedAt": record.get("startedAt"),
        "completedAt": record.get("completedAt"),
        "totalSeconds": record.get("totalSeconds"),
        "stages": record.get("stages", []),
        "failedStage": record.get("failedStage"),
        "error": record.get("error"),
        "metrics": record.get("metrics"),
        "regions": regions[:MAX_STORED_REGIONS],
        "parameters": deviation.get("parameters") if deviation else None,
        "registration": (
            without_matrix(record["registration"])
            if isinstance(record.get("registration"), dict)
            else None
        ),
    }
    return document, truncated


def _upload(bucket_name: str, app: Any, prefix: str, artifacts: dict[str, Path]) -> list[dict[str, Any]]:
    """Upload each artifact and describe where it landed."""
    from firebase_admin import storage as firebase_storage

    bucket = firebase_storage.bucket(bucket_name, app=app)
    uploaded: list[dict[str, Any]] = []
    for name, path in artifacts.items():
        path = Path(path)
        if not path.is_file():
            continue
        object_path = f"{prefix}/{path.name}"
        blob = bucket.blob(object_path)
        blob.upload_from_filename(str(path))
        entry: dict[str, Any] = {
            "name": name,
            "filename": path.name,
            "objectPath": object_path,
            "sizeBytes": path.stat().st_size,
            "url": None,
        }
        try:
            entry["url"] = blob.generate_signed_url(
                expiration=timedelta(days=SIGNED_URL_DAYS), version="v4"
            )
        except Exception as exc:  # noqa: BLE001 - a missing signer must not lose the upload
            LOG.info("Uploaded %s but could not sign a URL for it: %s", object_path, exc)
        uploaded.append(entry)
    return uploaded


def sync_run(
    *,
    user_id: str | None,
    project_id: str,
    dataset_id: str,
    stage: str,
    record: dict[str, Any],
    artifacts: dict[str, Path] | None = None,
    document_id: str | None = None,
) -> dict[str, Any]:
    """Store one completed run in Firestore, with its files in Cloud Storage.

    ``document_id`` names the run document. The API passes the run's own id, which is also
    the name of its folder in the run archive, so a document read back from Firestore says
    where that run's heatmap and reports are kept. Without one, Firestore generates an id,
    as it did for runs published before runs had ids.

    Returns a status describing what was written. It never raises: a run that could not
    be published is still a run that happened.
    """
    uid = firebase_uid(user_id)
    if uid is None:
        return _skipped(
            "Not signed in with a Firebase account, so there is no Firebase user to store this run under."
        )

    try:
        from firebase_admin import firestore

        from app.firebase_admin_config import get_firebase_app

        app = get_firebase_app()
        completed_at = record.get("completedAt") or _now()
        document, truncated = _trim(record)
        if stage == "registration":
            document = without_matrix(document)

        artifact_entries: list[dict[str, Any]] = []
        bucket_name = storage_bucket()
        storage_note: str | None = None
        if artifacts and bucket_name:
            artifact_entries = _upload(
                bucket_name,
                app,
                f"users/{uid}/projects/{project_id}/runs/{stage}/{completed_at}",
                artifacts,
            )
        elif artifacts:
            storage_note = (
                "Measurements were stored in Firestore. Set FIREBASE_STORAGE_BUCKET to also "
                "upload this run's files to Cloud Storage."
            )

        client = firestore.client(app=app)
        project_document = client.collection("users").document(uid).collection("projects").document(project_id)
        runs = project_document.collection("runs")
        run_document = runs.document(document_id) if document_id else runs.document()
        run_document.set(
            {
                **document,
                "stage": stage,
                "datasetId": dataset_id,
                "projectId": project_id,
                "artifacts": artifact_entries,
                "regionsTruncated": truncated,
                "isDemo": False,
                "syncedAt": _now(),
            }
        )
        # Keep the project document the dashboard lists in step with its latest run.
        project_document.set(
            {
                "id": project_id,
                "lastRunStage": stage,
                "lastRunAt": completed_at,
                "updatedAt": _now(),
                "analysisIsDemo": False,
            },
            merge=True,
        )
    except Exception as exc:  # noqa: BLE001 - publishing is optional, measuring is not
        LOG.warning("Could not publish the %s run for %s to Firebase: %s", stage, dataset_id, exc)
        return _skipped(f"Firebase is not reachable or not configured: {exc}")

    return {
        "synced": True,
        "reason": storage_note,
        "documentPath": f"users/{uid}/projects/{project_id}/runs/{run_document.id}",
        "artifacts": artifact_entries,
        "syncedAt": _now(),
    }


# --- A whole-pipeline analysis run --------------------------------------------------
#
# A stage run above is published once, after it has succeeded. A whole-pipeline run is
# published twice: once when it starts, so a page watching the project can see that an
# analysis is in flight, and once when it ends, with either its measurements or the error
# that stopped it. The run keeps the same document for both writes, named by the run id
# the backend generated, so the second write updates the first rather than racing it.
#
# The project document is the one the dashboard lists. Its measured figures are replaced
# only by a run that completed: a failed run records that it failed and leaves the last
# successful run's numbers exactly where they were.


def _run_path(uid: str, project_id: str, run_id: str) -> str:
    return f"users/{uid}/projects/{project_id}/runs/{run_id}"


def _project_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    """The fields the dashboard reads, taken from one completed run's own metrics.

    Nothing is computed here: each value is the measurement the analysis service already
    reported, under the name the web app's project record uses for it.
    """
    return {
        "status": "Completed",
        "deviations": metrics["deviatingRegions"],
        "conformance": metrics["withinTolerancePercent"],
        "maxDeviationMm": metrics.get("maxDeviationMm"),
        "points": metrics["pointsCompared"],
        "registrationRms": metrics.get("registrationRmseMm"),
    }


def start_analysis(
    *,
    user_id: str | None,
    project_id: str,
    dataset_id: str,
    run_id: str,
    started_at: str,
) -> dict[str, Any]:
    """Announce a run that has just started. Never raises."""
    uid = firebase_uid(user_id)
    if uid is None:
        return _skipped(
            "Not signed in with a Firebase account, so there is no Firebase user to store this run under."
        )

    try:
        from firebase_admin import firestore

        from app.firebase_admin_config import get_firebase_app

        app = get_firebase_app()
        client = firestore.client(app=app)
        project_document = (
            client.collection("users").document(uid).collection("projects").document(project_id)
        )
        project_document.collection("runs").document(run_id).set(
            {
                "runId": run_id,
                "stage": "analysis",
                "status": "running",
                "projectId": project_id,
                "datasetId": dataset_id,
                "startedAt": started_at,
                "completedAt": None,
                "artifacts": [],
                "isDemo": False,
                "syncedAt": _now(),
            }
        )
        project_document.set(
            {
                "id": project_id,
                "lastAnalysisId": run_id,
                "lastAnalysisStatus": "running",
                "lastAnalysisAt": started_at,
                "updatedAt": _now(),
                "analysisIsDemo": False,
            },
            merge=True,
        )
    except Exception as exc:  # noqa: BLE001 - publishing is optional, measuring is not
        LOG.warning("Could not announce analysis run %s for %s: %s", run_id, dataset_id, exc)
        return _skipped(f"Firebase is not reachable or not configured: {exc}")

    return {
        "synced": True,
        "reason": None,
        "documentPath": _run_path(uid, project_id, run_id),
        "artifacts": [],
        "syncedAt": _now(),
    }


def finish_analysis(
    *,
    user_id: str | None,
    project_id: str,
    dataset_id: str,
    run_id: str,
    record: dict[str, Any],
    artifacts: dict[str, Path] | None = None,
) -> dict[str, Any]:
    """Store the outcome of a finished run, measurements or error. Never raises."""
    uid = firebase_uid(user_id)
    if uid is None:
        return _skipped(
            "Not signed in with a Firebase account, so there is no Firebase user to store this run under."
        )

    completed = record.get("status") == "completed"
    metrics = record.get("metrics")
    try:
        from firebase_admin import firestore

        from app.firebase_admin_config import get_firebase_app

        app = get_firebase_app()
        document, truncated = analysis_document(record)

        artifact_entries: list[dict[str, Any]] = []
        bucket_name = storage_bucket()
        storage_note: str | None = None
        if artifacts and bucket_name:
            artifact_entries = _upload(
                bucket_name, app, f"users/{uid}/projects/{project_id}/runs/{run_id}", artifacts
            )
        elif artifacts:
            storage_note = (
                "Measurements were stored in Firestore. Set FIREBASE_STORAGE_BUCKET to also "
                "upload this run's files to Cloud Storage."
            )

        client = firestore.client(app=app)
        project_document = (
            client.collection("users").document(uid).collection("projects").document(project_id)
        )
        project_document.collection("runs").document(run_id).set(
            {
                **document,
                "stage": "analysis",
                "datasetId": dataset_id,
                "projectId": project_id,
                # The run's own list names the files on the backend's disk; ``artifacts``
                # names the same files in Cloud Storage. Both are kept, because a run
                # wrote its files whether or not a bucket was configured to receive them.
                "references": record.get("artifacts", []),
                "artifacts": artifact_entries,
                "regionsTruncated": truncated,
                "isDemo": False,
                "syncedAt": _now(),
            }
        )
        # A failed run is recorded as failed and nothing more. Replacing the measured
        # figures here would let a run that never produced a measurement erase the last
        # one that did.
        summary: dict[str, Any] = {
            "id": project_id,
            "lastAnalysisId": run_id,
            "lastAnalysisStatus": record.get("status"),
            "lastAnalysisAt": record.get("completedAt") or _now(),
            "lastAnalysisError": record.get("error"),
            "updatedAt": _now(),
            "analysisIsDemo": False,
        }
        if completed and isinstance(metrics, dict):
            summary.update(_project_summary(metrics))
            summary["lastRunStage"] = "analysis"
            summary["lastRunAt"] = record.get("completedAt")
        project_document.set(summary, merge=True)
    except Exception as exc:  # noqa: BLE001 - publishing is optional, measuring is not
        LOG.warning("Could not publish analysis run %s for %s: %s", run_id, dataset_id, exc)
        return _skipped(f"Firebase is not reachable or not configured: {exc}")

    return {
        "synced": True,
        "reason": storage_note,
        "documentPath": _run_path(uid, project_id, run_id),
        "artifacts": artifact_entries,
        "syncedAt": _now(),
    }


# --- Deleting a project -------------------------------------------------------------
#
# Unlike publishing, these raise. A deletion that did not happen must be reported as a
# failure, never as a status beside a success.

#: Firestore commits at most 500 writes in one batch.
DELETE_BATCH = 400


def _project_document(uid: str, project_id: str) -> tuple[Any, Any, Any]:
    from firebase_admin import firestore

    from app.firebase_admin_config import get_firebase_app

    app = get_firebase_app()
    client = firestore.client(app=app)
    return app, client, client.collection("users").document(uid).collection("projects").document(project_id)


def read_project(uid: str, project_id: str) -> dict[str, Any] | None:
    """This user's project document, or None when they have no such project."""
    snapshot = _project_document(uid, project_id)[2].get()
    return (snapshot.to_dict() or {}) if snapshot.exists else None


def delete_project(uid: str, project_id: str) -> int:
    """Delete a project's uploaded files, its runs and then its document.

    Firestore does not delete a subcollection with its parent, so the runs are deleted
    explicitly. The project document goes last: if anything before it fails, the project
    is still listed and the deletion can be retried. Returns the number of runs deleted.
    """
    app, client, project = _project_document(uid, project_id)

    bucket_name = storage_bucket()
    if bucket_name:
        from firebase_admin import storage as firebase_storage

        bucket = firebase_storage.bucket(bucket_name, app=app)
        for blob in bucket.list_blobs(prefix=f"users/{uid}/projects/{project_id}/"):
            blob.delete()

    runs = list(project.collection("runs").list_documents())
    for start in range(0, len(runs), DELETE_BATCH):
        batch = client.batch()
        for run in runs[start:start + DELETE_BATCH]:
            batch.delete(run)
        batch.commit()
    project.delete()
    return len(runs)
