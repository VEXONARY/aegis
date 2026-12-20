"""Caso de uso: proyectos activos de todos los propietarios.

Lo usa el scheduler de backups para programar los que tienen cron.
"""

from __future__ import annotations

from modules.projects.application.ports import ProjectRepository
from modules.projects.domain.entities import Project


class ListActiveProjects:
    def __init__(self, repo: ProjectRepository):
        self._repo = repo

    def execute(self) -> list[Project]:
        return self._repo.list(only_active=True)
