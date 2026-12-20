"""Lista negra en memoria de access tokens (JWT) revocados.

El access token es corto (JWT_TTL_MINUTES, 60 por defecto) y sin estado.
Al hacer logout se revoca su `jti` para invalidarlo de inmediato (no solo
cuando expira). La lista vive en memoria, como los refresh tokens: este
proyecto corre un único proceso y reiniciarlo vacía la lista (los tokens
siguen firmados y vigentes solo hasta su expiración).
"""

from __future__ import annotations

import threading
import time

_COOLDOWN_REFRESH_SECONDS = 60


class AccessBlacklist:
    def __init__(self, max_size: int = 5000) -> None:
        self._entries: dict[str, int] = {}  # jti -> exp (epoch)
        self._lock = threading.Lock()
        self._max_size = max_size
        self._last_prune = 0.0

    def revoke(self, jti: str, exp: int) -> None:
        with self._lock:
            self._prune_locked(time.time())
            if len(self._entries) >= self._max_size:
                self._evict_oldest_locked()
            self._entries[jti] = exp

    def is_revoked(self, jti: str | None) -> bool:
        if not jti:
            return False
        with self._lock:
            self._prune_locked(time.time())
            return jti in self._entries

    def _evict_oldest_locked(self) -> None:
        """Expulsa las entradas más próximas a expirar para no sobrepasar el límite.

        Nunca vacía la lista: un token revocado sigue inválido hasta que expira
        por sí solo. Las revocadas se descartan solo cuando su `exp` las
        invalidaría igualmente.
        """
        overflow = len(self._entries) - (self._max_size - 1)
        if overflow <= 0:
            return
        for jti in sorted(self._entries, key=self._entries.get)[:overflow]:
            del self._entries[jti]

    def _prune_locked(self, now: float) -> None:
        # La poda es barata y se ejecuta como mucho una vez por minuto.
        if now - self._last_prune < _COOLDOWN_REFRESH_SECONDS:
            return
        self._last_prune = now
        expired = [k for k, exp in self._entries.items() if exp < now]
        for k in expired:
            del self._entries[k]


class PersistentAccessBlacklist:
    """Lista persistente para el proceso de aplicación (misma interfaz)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last_purge = 0.0

    def revoke(self, jti: str, exp: int) -> None:
        from infrastructure.persistence.postgres import database as db
        db.execute(
            "INSERT INTO access_token_revocations (jti, expires_at) VALUES (?, ?) "
            "ON CONFLICT(jti) DO UPDATE SET expires_at = excluded.expires_at",
            (jti, exp),
        )

    def is_revoked(self, jti: str | None) -> bool:
        if not jti:
            return False
        from infrastructure.persistence.postgres import database as db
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
            if time.monotonic() - self._last_purge < _COOLDOWN_REFRESH_SECONDS and self._last_purge:
                return
            self._last_purge = time.monotonic()
        from infrastructure.persistence.postgres import database as db
        db.execute("DELETE FROM access_token_revocations WHERE expires_at < ?", (now,))


blacklist = PersistentAccessBlacklist()
