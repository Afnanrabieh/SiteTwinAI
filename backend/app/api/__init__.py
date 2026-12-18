"""API router composition."""

from fastapi import APIRouter

from app.api.analysis import router as analysis_router
from app.api.auth import router as auth_router
from app.api.pointcloud import router as pointcloud_router
from app.api.projects import router as projects_router
from app.api.uploads import router as uploads_router

router = APIRouter(prefix="/api")
router.include_router(auth_router)
router.include_router(projects_router)
router.include_router(uploads_router)
router.include_router(analysis_router)
router.include_router(pointcloud_router)


@router.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "available", "persistence": "none"}
