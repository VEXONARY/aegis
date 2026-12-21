"""Caso de uso: historial y estadísticas de backups de un proyecto del usuario."""

from __future__ import annotations

from dataclasses import dataclass

from modules.backups.application.ports import BackupHistoryRepository
from modules.backups.domain.entities import BackupRecord
from modules.backups.domain.rules import result_stats
from modules.projects.application.use_cases.get_project import GetProject
from modules.projects.domain.entities import Project

HISTORY_LIMIT = 25


@dataclass(frozen=True, slots=True)
class ProjectBackups:
    project: Project
    records: list[BackupRecord]
    stats: dict[str, int]


class ProjectHistory:
    def __init__(self, get_project: GetProject, history: BackupHistoryRepository):
        self._get_project = get_project
        self._history = history

    def execute(self, user: dict, project_id: int) -> ProjectBackups:
        project = self._get_project.execute(user, project_id)  # NotFound si no es suyo
        stats = result_stats(self._history.counts_by_result(project_id))
        records = self._history.recent(project_id, limit=HISTORY_LIMIT)
        return ProjectBackups(project=project, records=records, stats=stats)
