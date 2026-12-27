"""Caso de uso: purga de retención (al arrancar y cada lunes).

Borra auditoría e historial antiguos y sesiones caducadas. Vive en backups porque es parte del mantenimiento
programado del servicio, junto a los backups automáticos.
"""

from __future__ import annotations

from modules.audit.application.use_cases.purge_audit import PurgeAudit
from modules.backups.application.ports import BackupHistoryRepository
from modules.identity.application.use_cases.purge_sessions import PurgeSessions


class PurgeRetention:
    def __init__(
        self,
        purge_audit: PurgeAudit,
        history: BackupHistoryRepository,
        purge_sessions: PurgeSessions,
        *,
        audit_days: int,
        history_days: int,
    ):
        self._purge_audit = purge_audit
        self._history = history
        self._purge_sessions = purge_sessions
        self._audit_days = audit_days
        self._history_days = history_days

    def execute(self) -> dict:
        """Cuántas filas borró de auditoría, historial y sesiones."""
        return {
            "audit": self._purge_audit.execute(self._audit_days),
            "history": self._history.purge_older_than(self._history_days),
            "sessions": self._purge_sessions.execute(),
        }
