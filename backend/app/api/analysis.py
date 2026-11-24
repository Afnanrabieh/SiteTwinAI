"""Analysis endpoints; real point-cloud processing is not implemented yet."""

from fastapi import APIRouter, HTTPException

from app.state import projects

router = APIRouter(prefix="/projects/{project_id}/analysis", tags=["analysis"])


def _require_project(project_id: str) -> None:
    if project_id not in projects:
        raise HTTPException(status_code=404, detail="Project not found")


@router.post("", status_code=501)
def run_analysis(project_id: str) -> None:
    _require_project(project_id)
    raise HTTPException(
        status_code=501,
        detail="Point-cloud analysis is not implemented in this foundation.",
    )


@router.get("", status_code=501)
def get_analysis(project_id: str) -> None:
    _require_project(project_id)
    raise HTTPException(
        status_code=501,
        detail="No real analysis results exist because processing is not implemented.",
    )
