"""Caso de uso: generar un secreto TOTP pendiente de confirmación."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import Cipher, TotpService, UserRepository
from shared.domain.errors import InvalidInput


class TotpSetup:
    """Nunca desactiva un 2FA ya activo de forma silenciosa: si la cuenta ya
    tiene TOTP habilitado se exige el código actual, y el secreto nuevo queda
    en `totp_pending_secret` sin tocar el secreto en uso hasta el `confirm`.
    Así una sesión capturada sin pasar el 2FA no puede apagar la verificación
    de otro usuario, y quien re-registra su dispositivo no se queda sin factor.
    """

    def __init__(self, users: UserRepository, cipher: Cipher, totp: TotpService,
                 audit: LogAction):
        self._users = users
        self._cipher = cipher
        self._totp = totp
        self._audit = audit

    def execute(self, user_id: int, code: str | None) -> dict:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise InvalidInput("El usuario no existe.")
        if user.totp_enabled:
            if not self._totp.verify(self._cipher.open(user.totp_secret) or "", code or ""):
                raise InvalidInput("El código TOTP actual es incorrecto o ha caducado.")
        secret = self._totp.new_secret()
        self._users.set_totp_pending(user_id, self._cipher.seal(secret))
        otpauth = self._totp.provisioning_uri(secret, user.username)
        self._audit.execute("totp_setup", "ok", app_user_id=user_id)
        return {"secret": secret, "otpauth_url": otpauth}
