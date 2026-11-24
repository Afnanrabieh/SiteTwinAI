"""Non-persistent multipart upload contracts for design and as-built files."""

from typing import Literal

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.schemas.models import Project, UploadReceipt
from app.state import projects

router = APIRouter(prefix="/projects/{project_id}/uploads", tags=["uploads"])


def _require_project(project_id: str) -> Project:
    project = projects.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


async def _receive_upload(
    project_id: str,
    kind: Literal["design", "as-built"],
    file: UploadFile,
) -> UploadReceipt:
    project = _require_project(project_id)
    if kind == "design":
        project.hasDesignUpload = True
    else:
        project.hasAsBuiltUpload = True

    return UploadReceipt(
        projectId=project_id,
        kind=kind,
        filename=file.filename or "unnamed",
        sizeBytes=file.size or 0,
        stored=False,
        note="Received for the current development session only; file is not persisted.",
    )


@router.post("/design", response_model=UploadReceipt)
async def upload_design(
    project_id: str,
    file: UploadFile = File(...),
) -> UploadReceipt:
    return await _receive_upload(project_id, "design", file)


@router.post("/as-built", response_model=UploadReceipt)
async def upload_as_built(
    project_id: str,
    file: UploadFile = File(...),
) -> UploadReceipt:
    return await _receive_upload(project_id, "as-built", file)
