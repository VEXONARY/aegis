"""Caso de uso: eliminación lógica de un proyecto.

Desactiva el proyecto y libera el slug; el historial de backups y el
audit_log se conservan intactos.
"""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from application.ports.projects import ProjectRepository, ScheduleSync
from application.projects.get_project import PROJECT_NOT_FOUND
from application.projects.update_project import PROJECT_MISSING
from domain.projects.rules import archived_slug
from shared.domain.errors import InvalidInput, NotFound


class DeleteProject:
    def __init__(self, repo: ProjectRepository, schedule_sync: ScheduleSync, log_action: LogAction):
        self._repo = repo
        self._schedule_sync = schedule_sync
        self._log_action = log_action

    def execute(
        self,
        project_id: int,
        owner_user_id: int | None = None,
        *,
        audit: bool = True,
        sync: bool = True,
    ) -> None:
        if self._repo.get(project_id, owner_user_id) is None:
            raise NotFound(PROJECT_NOT_FOUND)
        current = self._repo.get_record(project_id, owner_user_id)
        if current is None:
            raise InvalidInput(PROJECT_MISSING)
        self._repo.soft_delete(project_id, archived_slug(current.id, current.slug), owner_user_id)
        if sync:
            self._schedule_sync.resync()
        if audit:
            self._log_action.execute(
                "app_proyecto_eliminar", "ok", app_user_id=owner_user_id,
                project_id=project_id, detalle="eliminación lógica, historial conservado",
            )
