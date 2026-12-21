"""Backups automáticos por proyecto (APScheduler).

Cada proyecto activo con `schedule` (cron de 5 campos) recibe un job que
ejecuta el caso de uso `RunScheduledBackup` (APScheduler lo corre en un
hilo, porque es síncrono).

Los jobs se resincronizan con `resync()` (al arrancar y tras cualquier
cambio de proyectos), así nunca quedan huérfanos ni duplicados: primero se
borran los jobs con prefijo `project_` y se vuelven a crear.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from apscheduler.triggers.cron import CronTrigger

from modules.projects.application.use_cases.list_active_projects import ListActiveProjects

logger = logging.getLogger(__name__)

_JOB_PREFIX = "project_"


class ApschedulerBackupScheduler:
    def __init__(self, active_projects: ListActiveProjects,
                 run_scheduled_backup: Callable[[int], None]) -> None:
        self._active_projects = active_projects
        self._run_scheduled_backup = run_scheduled_backup
        self._scheduler = None

    def bind(self, scheduler) -> None:
        """Registra el scheduler de APScheduler (lo crea main.py al arrancar)."""
        self._scheduler = scheduler

    def resync(self) -> None:
        """Reconstruye los jobs a partir del estado actual de los proyectos."""
        if self._scheduler is None:
            logger.info("Scheduler no disponible aún; jobs programados pendientes de bind().")
            return
        for job in list(self._scheduler.get_jobs()):
            if job.id.startswith(_JOB_PREFIX):
                job.remove()

        added = 0
        for project in self._active_projects.execute():
            if project.runner == "device":
                continue
            expr = (project.schedule or "").strip()
            if not expr:
                continue
            try:
                trigger = CronTrigger.from_crontab(expr, timezone="UTC")
            except Exception as exc:  # noqa: BLE001 - cron inválido en BD
                logger.warning("Cron inválido '%s' en proyecto '%s': %s", expr, project.slug, exc)
                continue
            self._scheduler.add_job(
                self._run_scheduled_backup,
                trigger,
                args=[project.id],
                id=f"{_JOB_PREFIX}{project.id}",
                replace_existing=True,
                coalesce=True,
                misfire_grace_time=1800,
                max_instances=1,
            )
            added += 1
            logger.info("Proyecto '%s': backup programado con cron '%s'", project.slug, expr)
        logger.info("Jobs programados sincronizados: %d proyecto(s) con cron.", added)
