"""Caso de uso: ejecutar el siguiente backup pedido desde la app.

El worker (`infrastructure/requested_jobs.py`) lo llama en bucle. Cada
trabajo termina en `completed` o `failed`, con su fila de historial y su
entrada de auditoría; si salió bien, la copia se sube fuera del sitio.
"""

from __future__ import annotations

import logging

from modules.audit.application.use_cases.log_action import LogAction
from modules.backups.application.ports import (
    BackupHistoryRepository,
    BackupJobRepository,
    BackupRunner,
    OffsiteStorage,
)
from modules.backups.domain.entities import BackupJob
from modules.projects.application.use_cases.get_backup_target import GetBackupTarget

logger = logging.getLogger(__name__)


class RunNextRequestedJob:
    def __init__(
        self,
        jobs: BackupJobRepository,
        targets: GetBackupTarget,
        runner: BackupRunner,
        history: BackupHistoryRepository,
        log_action: LogAction,
        offsite: OffsiteStorage,
    ):
        self._jobs = jobs
        self._targets = targets
        self._runner = runner
        self._history = history
        self._log_action = log_action
        self._offsite = offsite

    def execute(self) -> bool:
        """Ejecuta un trabajo en cola. False si no había ninguno."""
        job = self._jobs.claim_next()
        if job is None:
            return False
        self._run(job)
        return True

    def _run(self, job: BackupJob) -> None:
        try:
            target = self._targets.execute(job.project_id)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo cargar el proyecto del trabajo %s", job.id)
            self._jobs.finish(job.id, "failed", "No se pudo cargar el proyecto.", None)
            return
        if target is None or not target.project.activo:
            detail = "El proyecto ya no está activo."
            history_id = self._history.record(job.project_id, "error", detalle=detail)
            self._jobs.finish(job.id, "failed", detail, history_id)
            return

        project = target.project
        if project.runner == "device":
            detail = "Esta conexión se respalda desde el dispositivo Android."
            history_id = self._history.record(project.id, "error", detalle=detail)
            self._jobs.finish(job.id, "failed", detail, history_id)
            return
        try:
            result = self._runner.run(project, target.connection)
            history_id = self._history.record(
                project.id, "ok" if result.ok else "error",
                tamaño_archivo=result.tamaño_archivo,
                ruta_archivo=result.ruta_archivo,
                detalle=result.detalle,
            )
            status = "completed" if result.ok else "failed"
            self._jobs.finish(job.id, status, result.detalle, history_id)
            self._log_action.execute(
                "app_backup", "ok" if result.ok else "error",
                app_user_id=job.requested_by, project_id=project.id,
                detalle=f"job={job.id}: {result.detalle}",
            )
            if result.ok:
                self._offsite.sync_new_backups()
        except Exception:  # noqa: BLE001
            logger.exception("Falló el trabajo de backup de la app %s", job.id)
            detail = "Error interno al ejecutar el backup. Revisa los logs del servidor."
            history_id = self._history.record(project.id, "error", detalle=detail)
            self._jobs.finish(job.id, "failed", detail, history_id)
            self._log_action.execute("app_backup", "error", app_user_id=job.requested_by,
                                     project_id=project.id, detalle=f"job={job.id}: fallo interno")
