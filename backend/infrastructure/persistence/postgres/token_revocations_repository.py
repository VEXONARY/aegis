"""Lista negra persistente de access tokens (tabla `access_token_revocations`).

Al hacer logout se revoca el `jti` del access token para invalidarlo de
inmediato, no solo cuando expira.
"""

from __future__ import annotations

import threading
import time

from infrastructure.persistence.postgres import database as db

_PURGE_COOLDOWN_SECONDS = 60


class PostgresTokenRevocationRepository:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_purge = 0.0

    def revoke(self, jti: str, exp: int) -> None:
        db.execute(
            "INSERT INTO access_token_revocations (jti, expires_at) VALUES (?, ?) "
            "ON CONFLICT(jti) DO UPDATE SET expires_at = excluded.expires_at",
            (jti, exp),
        )

    def is_revoked(self, jti: str | None) -> bool:
        if not jti:
            return False
        now = int(time.time())
        self._purge_expired(now)
        # El filtro por expires_at basta para decidir: la limpieza solo libera espacio.
        return db.fetch_one(
            "SELECT 1 FROM access_token_revocations WHERE jti = ? AND expires_at >= ?",
            (jti, now),
        ) is not None

    def _purge_expired(self, now: int) -> None:
        """Borra revocaciones caducadas como mucho una vez por minuto, no en cada petición."""
        with self._lock:
            if time.monotonic() - self._last_purge < _PURGE_COOLDOWN_SECONDS and self._last_purge:
                return
            self._last_purge = time.monotonic()
        db.execute("DELETE FROM access_token_revocations WHERE expires_at < ?", (now,))
