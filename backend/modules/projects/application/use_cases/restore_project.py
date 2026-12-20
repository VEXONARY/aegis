"""Caso de uso: reactivar un proyecto desde la vista de eliminados."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.projects.application.ports import ProjectRepository, ScheduleSync
from modules.projects.application.messages import PROJECT_MISSING
from modules.projects.domain import rules
from shared.domain.errors import InvalidInput


class RestoreProject:
    def __init__(self, repo: ProjectRepository, schedule_sync: ScheduleSync, log_action: LogAction):
        self._repo = repo
        self._schedule_sync = schedule_sync
        self._log_action = log_action

    def execute(
        self,
        project_id: int,
        slug: str | None = None,
        owner_user_id: int | None = None,
        *,
        audit: bool = True,
        sync: bool = True,
    ) -> None:
        current = self._repo.get_record(project_id, owner_user_id)
        if current is None:
            raise InvalidInput(PROJECT_MISSING)
        candidate = (slug or "").strip() or rules.restored_slug(current.slug)
        if not rules.SLUG_RE.match(candidate):
            raise InvalidInput("Slug inválido para restaurar.")
        if self._repo.slug_taken(candidate, exclude_id=project_id):
            raise InvalidInput(f"El slug '{candidate}' ya está en uso por otro proyecto.")
        self._repo.restore(project_id, candidate, owner_user_id)
        if sync:
            self._schedule_sync.resync()
        if audit:
            self._log_action.execute(
                "app_proyecto_restaurar", "ok", app_user_id=owner_user_id, project_id=project_id,
            )
