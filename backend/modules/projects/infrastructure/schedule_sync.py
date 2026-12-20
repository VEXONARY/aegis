"""Adaptador `ScheduleSync`: reprograma los backups tras cambiar proyectos.

Envuelve `backup.scheduler_jobs.resync` (el paquete `backup/` se mueve en la
Task 8). Se importa al llamar para no crear un ciclo con las fachadas de
`services/` que usa el scheduler.
"""

from __future__ import annotations


class SchedulerJobsSync:
    def resync(self) -> None:
        from backup import scheduler_jobs

        scheduler_jobs.resync()
