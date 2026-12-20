"""Caso de uso: listar, paginadas, las copias de los proyectos del usuario."""

from __future__ import annotations

from modules.backups.application.ports import BackupHistoryRepository
from modules.backups.domain.entities import BackupPage


class ListBackups:
    def __init__(self, history: BackupHistoryRepository):
        self._history = history

    def execute(self, user: dict, page: int, page_size: int) -> BackupPage:
        return self._history.page_for_owner(user["id"], page_size, (page - 1) * page_size)
