"""Caso de uso: purga de retención de la auditoría."""

from __future__ import annotations

from modules.audit.application.ports import AuditRepository


class PurgeAudit:
    def __init__(self, repo: AuditRepository):
        self._repo = repo

    def execute(self, days: int) -> int:
        """Borra entradas de más de `days` días. Devuelve cuántas borró."""
        return self._repo.purge_older_than(days)
