"""Caso de uso: confirmar el correo con el código recibido."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from application.identity.email_verification import EmailVerification
from shared.domain.errors import InvalidInput

INVALID_CODE = "El código no es correcto o ya venció. Revísalo o pide uno nuevo."
INVALID_CODE_DETAIL = "código incorrecto o vencido"


class VerifyEmail:
    def __init__(self, verification: EmailVerification, log_action: LogAction):
        self._verification = verification
        self._log_action = log_action

    def execute(self, email: str, code: str) -> int:
        user_id = self._verification.verify(email, code)
        if user_id is None:
            self._log_action.execute("email_verify", "error", detalle=INVALID_CODE_DETAIL)
            raise InvalidInput(INVALID_CODE)
        self._log_action.execute("email_verify", "ok", app_user_id=user_id)
        return user_id
