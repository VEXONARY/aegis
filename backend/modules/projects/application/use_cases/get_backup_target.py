"""Caso de uso: proyecto y conexión en claro para hacer su backup.

Lo usan el scheduler y el worker de backups, que no actúan en nombre de un
usuario: no filtra por propietario ni por estado (quien llama decide qué
hacer con un proyecto inactivo).
"""

from __future__ import annotations

from modules.projects.application.ports import ProjectRepository
from modules.projects.domain.entities import BackupTarget


class GetBackupTarget:
    def __init__(self, repo: ProjectRepository):
        self._repo = repo

    def execute(self, project_id: int) -> BackupTarget | None:
        project = self._repo.get(project_id)
        if project is None:
            return None
        return BackupTarget(project=project, connection=self._repo.get_connection(project_id))
