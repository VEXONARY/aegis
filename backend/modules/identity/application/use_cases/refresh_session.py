"""Caso de uso: renovar la sesión con el refresh token (rotación)."""

from __future__ import annotations

from modules.identity.application.ports import RefreshSessionStore, UserRepository
from modules.identity.application.use_cases.login import LoginResult
from shared.domain.errors import Unauthorized

SESSION_EXPIRED = "Sesión expirada."


class RefreshSession:
    def __init__(self, sessions: RefreshSessionStore, users: UserRepository):
        self._sessions = sessions
        self._users = users

    def execute(self, refresh_token: str | None) -> LoginResult:
        rotated = self._sessions.validate_and_rotate(refresh_token) if refresh_token else None
        if rotated is None:
            raise Unauthorized(SESSION_EXPIRED)
        new_refresh, session = rotated
        user = self._users.get_by_id(session.user_id)
        # Si el usuario fue eliminado o desactivado, se rechaza la renovación y se
        # revoca la sesión: no seguimos rotando tokens de forma inútil.
        if user is None or not user.activo:
            self._sessions.revoke(new_refresh)
            raise Unauthorized(SESSION_EXPIRED)
        return LoginResult(user, new_refresh)
