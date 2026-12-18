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
) -> dict[str, Any]:
    """Store one completed run in Firestore, with its files in Cloud Storage.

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
        run_document = project_document.collection("runs").document()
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
