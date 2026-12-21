"""Caso de uso: cerrar la sesión (refresh token y access token presentes)."""

from __future__ import annotations

from modules.identity.application.ports import AccessBlacklist, RefreshSessionStore, TokenService


class Logout:
    def __init__(
        self,
        sessions: RefreshSessionStore,
        tokens: TokenService,
        blacklist: AccessBlacklist,
    ):
        self._sessions = sessions
        self._tokens = tokens
        self._blacklist = blacklist

    def execute(self, access_token: str | None, refresh_token: str | None) -> None:
        if refresh_token:
            self._sessions.revoke(refresh_token)
        # Invalida también el access token presente (si lo hay).
        if not access_token:
            return
        claims = self._tokens.decode(access_token)
        if claims and claims.get("jti"):
            self._blacklist.revoke(claims["jti"], int(claims.get("exp", 0)))
