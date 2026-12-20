"""Caso de uso: desactivar el 2FA (requiere el código actual como confirmación)."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import Cipher, TotpService, UserRepository
from shared.domain.errors import InvalidInput


class TotpDisable:
    def __init__(self, users: UserRepository, cipher: Cipher, totp: TotpService,
                 audit: LogAction):
        self._users = users
        self._cipher = cipher
        self._totp = totp
        self._audit = audit

    def execute(self, user_id: int, code: str) -> None:
        try:
            self._check(user_id, code)
        except InvalidInput as exc:
            self._audit.execute("totp_disable", "error", app_user_id=user_id,
                                detalle=exc.message)
            raise
        self._users.disable_totp(user_id)
        self._audit.execute("totp_disable", "ok", app_user_id=user_id)

    def _check(self, user_id: int, code: str) -> None:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise InvalidInput("El usuario no existe.")
        if not user.totp_enabled:
            raise InvalidInput("El 2FA ya está desactivado para este usuario.")
        if not self._totp.verify(self._cipher.open(user.totp_secret) or "", code):
            raise InvalidInput("El código TOTP es incorrecto o ha caducado.")
