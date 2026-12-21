"""Caso de uso: encolar un backup pedido desde la app (idempotente por clave)."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.backups.application.ports import BackupJobRepository
from modules.backups.domain.entities import BackupJob
from modules.projects.application.messages import PROJECT_NOT_FOUND
from modules.projects.application.use_cases.get_project import GetProject
from shared.domain.errors import InvalidInput, NotFound

MAX_KEY_LENGTH = 200


class EnqueueBackup:
    def __init__(self, get_project: GetProject, jobs: BackupJobRepository, log_action: LogAction):
        self._get_project = get_project
        self._jobs = jobs
        self._log_action = log_action

    def execute(self, user: dict, project_id: int, idempotency_key: str | None) -> BackupJob:
        """Lanza `Conflict` si la clave ya se usó para otro proyecto."""
        # El proyecto se comprueba antes que la clave (orden de respuestas de siempre).
        project = self._get_project.execute(user, project_id)
        if not project.activo:
            raise NotFound(PROJECT_NOT_FOUND)
        if project.runner == "device":
            raise InvalidInput("Esta conexión se respalda desde el dispositivo Android.")
        key = (idempotency_key or "").strip()
        if not key or len(key) > MAX_KEY_LENGTH:
            raise InvalidInput("Envía una cabecera Idempotency-Key válida.")
        job = self._jobs.create(project_id, user["id"], key)
        self._log_action.execute("app_backup_solicitado", "ok", app_user_id=user["id"],
                                 project_id=project_id, detalle=f"job={job.id}")
        return job
