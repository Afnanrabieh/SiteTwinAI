"""Development-only in-memory state; restarting the API clears all projects."""

from app.schemas.models import Project

projects: dict[str, Project] = {}
