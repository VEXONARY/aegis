"""Caso de uso: backup programado de un proyecto (lo lanza el scheduler).

Registra el resultado en el historial y la auditoría y, si salió bien,
sube la copia fuera del sitio. Nunca lanza: un fallo no debe matar el job
del scheduler.
"""

from __future__ import annotations

import logging

from modules.audit.application.use_cases.log_action import LogAction
from modules.backups.application.ports import BackupHistoryRepository, BackupRunner, OffsiteStorage
from modules.projects.application.use_cases.get_backup_target import GetBackupTarget

logger = logging.getLogger(__name__)


class RunScheduledBackup:
    def __init__(
        self,
        targets: GetBackupTarget,
        runner: BackupRunner,
        history: BackupHistoryRepository,
        log_action: LogAction,
        offsite: OffsiteStorage,
    ):
        self._targets = targets
        self._runner = runner
        self._history = history
        self._log_action = log_action
        self._offsite = offsite

    def execute(self, project_id: int) -> None:
        try:
            target = self._targets.execute(project_id)
        except Exception as exc:  # noqa: BLE001 - no dejar morir el job del scheduler
            logger.exception("Job programado id=%s: no se pudo cargar el proyecto: %s", project_id, exc)
            return
        if target is None or not target.project.activo:
            logger.info("Job programado ignorado: proyecto id=%s no está activo.", project_id)
            return

        project = target.project
        if project.runner == "device":
            logger.info("Backup programado de '%s' omitido: lo ejecuta Android.", project.slug)
            return
        log = logger.getChild(project.slug)
        log.info("Backup programado iniciando para '%s'...", project.slug)
        try:
            result = self._runner.run(project, target.connection)
        except Exception as exc:  # noqa: BLE001 - el runner no debería lanzar, doble red
            msg = f"Error inesperado ejecutando el backup: {exc}"
            log.exception("Backup programado '%s': %s", project.slug, msg)
            self._history.record(project_id, "error", detalle=msg)
            self._log_action.execute("auto_backup", "error", project_id=project_id, detalle=msg)
            return

        if result.ok:
            self._history.record(
                project_id, "ok",
                tamaño_archivo=result.tamaño_archivo,
                ruta_archivo=result.ruta_archivo,
                detalle=result.detalle,
            )
            self._log_action.execute("auto_backup", "ok", project_id=project_id,
                                     detalle=f"programado: {result.detalle}")
            log.info("Backup programado completado: %s", result.detalle)
            self._sync_offsite()
        else:
            self._history.record(project_id, "error", detalle=result.detalle)
            self._log_action.execute("auto_backup", "error", project_id=project_id,
                                     detalle=f"programado: {result.detalle}")
            log.error("Backup programado FALLÓ para '%s': %s", project.slug, result.detalle)

    def _sync_offsite(self) -> None:
        """Copia fuera del sitio (best-effort); los fallos ya avisan por su cuenta."""
        try:
            summary = self._offsite.sync_new_backups()
            if summary["enabled"] and summary["uploaded"]:
                logger.info("Copia off-site: %d subido(s).", summary["uploaded"])
        except Exception as exc:  # noqa: BLE001
            logger.exception("Sincronización off-site falló: %s", exc)
