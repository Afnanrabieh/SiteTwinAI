"""Project creation, listing and deletion endpoints."""

import logging
import re

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException

from app.api.auth import verify_session
from app.api.pointcloud import _run_is_in_flight
from app.schemas.models import Project, ProjectCreate
from app.services import dataset_storage, firebase_sync, run_archive
from app.state import projects

LOG = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["projects"])


def _dataset_id(project_id: str, project: dict) -> str:
    """The project's dataset, derived as ``toDatasetId`` in the web app does when unset."""
    source = str(project.get("datasetId") or project_id)
    cleaned = re.sub(r"^[^A-Za-z0-9]+", "", re.sub(r"[^A-Za-z0-9._-]", "-", source))
    return (cleaned or "dataset")[:64]


@router.get("", response_model=list[Project])
def list_projects() -> list[Project]:
    return list(projects.values())


@router.post("", response_model=Project, status_code=201)
def create_project(payload: ProjectCreate) -> Project:
    project_id = str(uuid4())
    project = Project(
        id=project_id,
        name=payload.name,
        site=payload.site,
        description=payload.description or "",
        createdAt=datetime.now(timezone.utc).isoformat(),
        hasDesignUpload=False,
        hasAsBuiltUpload=False,
    )
    projects[project_id] = project
    return project


@router.delete("/{project_id}")
def delete_project(project_id: str, authorization: str | None = Header(default=None)) -> dict:
    """Permanently delete one of the signed-in user's projects and everything under it.

    The project is looked up under the caller's own Firebase uid, so nobody can delete a
    project that is not theirs. Its files go first and its Firestore document last, so a
    deletion that fails part-way leaves the project listed and can be retried.
    """
    uid = firebase_sync.firebase_uid(verify_session(authorization)["id"])
    if uid is None:
        raise HTTPException(403, "Sign in with your SiteTwin Firebase account to delete a project.")

    try:
        project = firebase_sync.read_project(uid, project_id)
    except Exception as exc:  # noqa: BLE001 - whatever the client raised, nothing was deleted
        LOG.warning("Could not read project %s before deleting it: %s", project_id, exc)
        raise HTTPException(503, "Firebase could not be reached, so nothing was deleted. Try again.") from exc
    if project is None:
        raise HTTPException(404, "This project no longer exists.")

    try:
        dataset_id = dataset_storage.safe_id(_dataset_id(project_id, project))
    except dataset_storage.StorageError as exc:
        raise HTTPException(400, str(exc)) from exc
    # A run that finishes after the deletion would write the project back to Firestore.
    if _run_is_in_flight(dataset_storage.read_analysis(dataset_id)):
        raise HTTPException(409, "An analysis is running for this project. Wait for it to finish before deleting it.")

    try:
        run_archive.delete_dataset(dataset_id)
        dataset_storage.delete(dataset_id)
    except OSError as exc:
        LOG.warning("Could not delete the files of project %s: %s", project_id, exc)
        raise HTTPException(
            500, "Some of this project's files could not be deleted; one may be open. Close it and try again."
        ) from exc
    try:
        runs = firebase_sync.delete_project(uid, project_id)
    except Exception as exc:  # noqa: BLE001 - reported to the user as an unfinished deletion
        LOG.warning("Could not delete project %s from Firebase: %s", project_id, exc)
        raise HTTPException(
            503, "The project's files were deleted, but Firebase could not remove its records. Try again."
        ) from exc
    return {"projectId": project_id, "deletedRuns": runs}
