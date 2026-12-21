"""Caso de uso: validar el código TOTP del segundo paso del login."""

from __future__ import annotations

from modules.identity.application.ports import Cipher, TotpService, UserRepository


class VerifyTotpCode:
    def __init__(self, users: UserRepository, cipher: Cipher, totp: TotpService):
        self._users = users
        self._cipher = cipher
        self._totp = totp

    def execute(self, user_id: int, code: str | None) -> bool:
        if not code:
            return False
        user = self._users.get_by_id(user_id)
        if user is None or not user.totp_enabled or not user.totp_secret:
            return False
        secret = self._cipher.open(user.totp_secret)
        return bool(secret) and self._totp.verify(secret, code.strip())
