"""Refresh tokens persistentes para la API.

El access token (JWT) es corto y viaja en `Authorization: Bearer`. La sesión
de larga duración vive en un *refresh token* opaco guardado en cookie
`HttpOnly` (inaccesible a JS), que se rota en cada uso y expira tras 7 días
por defecto.

Los tokens se persisten en PostgreSQL (tabla `refresh_sessions`) para que las
sesiones sobrevivan a reinicios del contenedor. Solo se guarda el hash
SHA-256 del token, nunca el token en claro, de modo que un volcado de la BD
no exponga credenciales utilizables.
"""

from __future__ import annotations

import hashlib
import secrets
import time

from infrastructure.persistence.postgres import database as db
from infrastructure.config import settings


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class RefreshTokenStore:
    def create(self, user: dict) -> str:
        """Crea una sesión y devuelve el token en claro (única vez que existe)."""
        token = secrets.token_urlsafe(48)
        now = time.time()
        db.execute(
            """
            INSERT INTO refresh_sessions (token_hash, user_id, username, rol, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (_hash_token(token), user["id"], user["username"], user["rol"],
             now, now + settings().refresh_ttl_seconds),
        )
        self._purge_expired()
        return token

    def validate_and_rotate(self, token: str) -> tuple[str, dict] | None:
        """Valida el token; si es válido lo invalida y emite uno nuevo (rotación).

        La validación, la revocación y la emisión se hacen en una única
        transacción. El `DELETE` es el que da el derecho único: si otro hilo
        o petición ya rotó/revocó el mismo token (replay), no borra ninguna
        fila y esta llamada se descarta sin emitir una sesión nueva, de modo
        que el mismo token nunca genera dos sesiones válidas a la vez.
        """
        if not token:
            return None
        now = time.time()
        token_hash = _hash_token(token)
        with db.connect() as conn:
            conn.execute("DELETE FROM refresh_sessions WHERE expires_at <= ?", (now,))
            row = conn.execute(
                "SELECT user_id, username, rol FROM refresh_sessions "
                "WHERE token_hash = ? AND expires_at > ?",
                (token_hash, now),
            ).fetchone()
            if row is None:
                return None
            cur = conn.execute("DELETE FROM refresh_sessions WHERE token_hash = ?", (token_hash,))
            if cur.rowcount == 0:
                return None
            new_token = secrets.token_urlsafe(48)
            conn.execute(
                "INSERT INTO refresh_sessions (token_hash, user_id, username, rol, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (_hash_token(new_token), row["user_id"], row["username"], row["rol"],
                 now, now + settings().refresh_ttl_seconds),
            )
        entry = {
            "id": row["user_id"],
            "user_id": row["user_id"],
            "username": row["username"],
            "rol": row["rol"],
        }
        return new_token, entry

    def revoke_user_sessions(self, user_id: int) -> int:
        """Revoca todas las sesiones de un usuario (p. ej. tras cambiar su password)."""
        with db.connect() as conn:
            cur = conn.execute("DELETE FROM refresh_sessions WHERE user_id = ?", (user_id,))
            return cur.rowcount

    def revoke(self, token: str) -> None:
        if not token:
            return
        db.execute("DELETE FROM refresh_sessions WHERE token_hash = ?", (_hash_token(token),))

    def _purge_expired(self) -> None:
        """Borra sesiones vencidas (se invoca al crear una nueva)."""
        db.execute("DELETE FROM refresh_sessions WHERE expires_at <= ?", (time.time(),))


def purge_expired_sessions() -> int:
    """Purga sesiones expiradas (job semanal de retención). Devuelve nº eliminado.

    En uso normal `RefreshTokenStore` ya limpia vencidas en cada login/rotación,
    pero tras periodos sin actividad quedan filas; la purga semanal la cubre.
    """
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM refresh_sessions WHERE expires_at <= ?", (time.time(),))
        return cur.rowcount


refresh_store = RefreshTokenStore()