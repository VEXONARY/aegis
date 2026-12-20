"""Caso de uso: listar los proyectos del usuario."""

from __future__ import annotations

from modules.projects.application.ports import ProjectRepository
from modules.projects.domain.entities import Project
from modules.projects.domain.rules import validate_provider
from shared.domain.errors import Forbidden


class ListProjects:
    def __init__(self, repo: ProjectRepository):
        self._repo = repo

    def execute(self, user: dict, estado: str = "activos", provider: str | None = None) -> list[Project]:
        # Los proyectos desactivados se gestionan solo desde admin.
        if estado in ("eliminados", "todos") and user.get("rol") != "admin":
            raise Forbidden("Solo los administradores pueden ver proyectos desactivados.")
        if provider:
            provider = validate_provider(provider)
        if estado == "eliminados":
            return [p for p in self._repo.list(False, provider, user["id"]) if not p.activo]
        if estado == "todos":
            return self._repo.list(False, provider, user["id"])
        return self._repo.list(True, provider, user["id"])
