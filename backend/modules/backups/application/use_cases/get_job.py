"""Caso de uso: consultar un trabajo de backup del usuario."""

from __future__ import annotations

from modules.backups.application.ports import BackupJobRepository
from modules.backups.domain.entities import BackupJob
from shared.domain.errors import NotFound


class GetBackupJob:
    def __init__(self, jobs: BackupJobRepository):
        self._jobs = jobs

    def execute(self, user: dict, job_id: str) -> BackupJob:
        job = self._jobs.get(job_id, owner_user_id=user["id"])
        if job is None:
            raise NotFound("Trabajo de backup no encontrado.")
        return job
