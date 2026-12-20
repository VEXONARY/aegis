"""Fachada temporal: se elimina en la Task 9.

Refresh tokens persistentes. Mantiene la API vieja (`RefreshTokenStore`,
`refresh_store`, `purge_expired_sessions`) y delega en el repositorio de
IdentityModule (`modules.identity.infrastructure.refresh_sessions_repository`).
"""

from __future__ import annotations

from services._composition import get_app_module


class RefreshTokenStore:
    def create(self, user: dict) -> str:
        """Crea una sesión y devuelve el token en claro (única vez que existe)."""
        sessions = get_app_module().identity.refresh_sessions
        return sessions.create(user["id"], user["username"], user["rol"])

    def validate_and_rotate(self, token: str) -> tuple[str, dict] | None:
        """Valida el token; si es válido lo invalida y emite uno nuevo (rotación)."""
        rotated = get_app_module().identity.refresh_sessions.validate_and_rotate(token)
        if rotated is None:
            return None
        new_token, session = rotated
        entry = {
            "id": session.user_id,
            "user_id": session.user_id,
            "username": session.username,
            "rol": session.rol,
        }
        return new_token, entry

    def revoke_user_sessions(self, user_id: int) -> int:
        """Revoca todas las sesiones de un usuario (p. ej. tras cambiar su password)."""
        return get_app_module().identity.refresh_sessions.revoke_user(user_id)

    def revoke(self, token: str) -> None:
        get_app_module().identity.refresh_sessions.revoke(token)


def purge_expired_sessions() -> int:
    """Purga sesiones expiradas (job semanal de retención). Devuelve nº eliminado."""
    return get_app_module().identity.refresh_sessions.purge_expired()


refresh_store = RefreshTokenStore()
