"""Caso de uso: purga de retención de las sesiones (refresh tokens) caducadas."""

from __future__ import annotations

from modules.identity.application.ports import RefreshSessionStore


class PurgeSessions:
    def __init__(self, sessions: RefreshSessionStore):
        self._sessions = sessions

    def execute(self) -> int:
        """Borra las sesiones caducadas. Devuelve cuántas borró."""
        return self._sessions.purge_expired()
