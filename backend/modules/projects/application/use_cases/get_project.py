"""Caso de uso: leer un proyecto del usuario."""

from __future__ import annotations

from modules.projects.application.messages import PROJECT_NOT_FOUND
from modules.projects.application.ports import ProjectRepository
from modules.projects.domain.entities import Project
from shared.domain.errors import NotFound



class GetProject:
    def __init__(self, repo: ProjectRepository):
        self._repo = repo

    def execute(self, user: dict, project_id: int) -> Project:
        project = self._repo.get(project_id, user["id"])
        # Los proyectos desactivados solo los ve un admin (coherente con el listado).
        if project is None or (not project.activo and user.get("rol") != "admin"):
            raise NotFound(PROJECT_NOT_FOUND)
        return project
