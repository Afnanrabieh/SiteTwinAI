"""Project creation and listing endpoints."""

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter

from app.schemas.models import Project, ProjectCreate
from app.state import projects

router = APIRouter(prefix="/projects", tags=["projects"])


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
