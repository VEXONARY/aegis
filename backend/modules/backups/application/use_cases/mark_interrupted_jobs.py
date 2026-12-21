"""Caso de uso: al arrancar, los trabajos que quedaron en curso se dan por interrumpidos."""

from __future__ import annotations

from modules.backups.application.ports import BackupJobRepository


class MarkInterruptedJobs:
    def __init__(self, jobs: BackupJobRepository):
        self._jobs = jobs

    def execute(self) -> int:
        return self._jobs.interrupt_running()
