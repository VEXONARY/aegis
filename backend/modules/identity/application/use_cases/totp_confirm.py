"""Caso de uso: validar el código contra el secreto pendiente y activar el 2FA."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.ports import Cipher, RefreshSessionStore, TotpService, UserRepository
from shared.domain.errors import InvalidInput


class TotpConfirm:
    def __init__(self, users: UserRepository, cipher: Cipher, totp: TotpService,
                 sessions: RefreshSessionStore, audit: LogAction):
        self._users = users
        self._cipher = cipher
        self._totp = totp
        self._sessions = sessions
        self._audit = audit

    def execute(self, user_id: int, code: str) -> None:
        try:
            pending = self._pending_secret(user_id, code)
        except InvalidInput as exc:
            self._audit.execute("totp_confirm", "error", app_user_id=user_id,
                                detalle=exc.message)
            raise
        self._users.enable_totp(user_id, self._cipher.seal(pending))
        # Al activar el 2FA se revocan las sesiones abiertas antes de tenerlo:
        # una cookie de refresh robada deja de servir sin pasar el segundo factor.
        self._sessions.revoke_user(user_id)
        self._audit.execute("totp_confirm", "ok", app_user_id=user_id)

    def _pending_secret(self, user_id: int, code: str) -> str:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise InvalidInput("El usuario no existe.")
        pending = self._cipher.open(user.totp_pending_secret)
        if not pending:
            raise InvalidInput("No hay un secreto TOTP pendiente de confirmar.")
        if not self._totp.verify(pending, code):
            raise InvalidInput("El código TOTP es incorrecto o ha caducado.")
        return pending
