"""Caso de uso: identificar al usuario de un access token (Bearer).

Revalida el token CONTRA LA BASE en cada petición: si el usuario fue
desactivado o eliminado, o su rol cambió, la sesión vigente pierde acceso de
inmediato (no hay que esperar a que expire el JWT).
"""

from __future__ import annotations

from modules.identity.application.ports import AccessBlacklist, TokenService, UserRepository
from shared.domain.errors import Unauthorized

INVALID_SESSION = "Tu sesión no es válida. Vuelve a iniciar sesión."
SESSION_CLOSED = "Sesión cerrada. Vuelve a iniciar sesión."
USER_GONE = "Sesión no válida: el usuario fue eliminado o desactivado."


class ResolveSession:
    def __init__(self, tokens: TokenService, blacklist: AccessBlacklist, users: UserRepository):
        self._tokens = tokens
        self._blacklist = blacklist
        self._users = users

    def execute(self, token: str) -> dict:
        """Devuelve {"id", "username", "rol"} o lanza Unauthorized."""
        claims = self._tokens.decode(token)
        if claims is None:
            raise Unauthorized(INVALID_SESSION)

        # Token revocado en logout: se invalida de inmediato (no se espera a
        # expirar). Se comprueba antes de consultar al usuario.
        if self._blacklist.is_revoked(claims.get("jti")):
            raise Unauthorized(SESSION_CLOSED)

        user = self._users.get_by_id(int(claims["sub"]))
        if user is None or not user.activo:
            raise Unauthorized(USER_GONE)
        # Nota: el bloqueo por intentos fallidos es por (usuario, IP) y solo
        # aplica al login. No se comprueba aquí para que un tercero no pueda
        # tumbar una sesión ya autenticada provocando fallos de login (DoS).

        # Rol y nombre SIEMPRE vienen de la BD (los cambios aplican al instante).
        return {
            "id": user.id,
            "username": user.username,
            "rol": user.rol,
        }
