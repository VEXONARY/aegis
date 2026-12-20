"""Caso de uso: reenviar el código de verificación (respuesta uniforme)."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.messages import EMAIL_FAILED_DETAIL
from modules.identity.application.verification_codes import EmailVerificationCodes
from shared.domain.errors import Unavailable


class ResendCode:
    def __init__(self, verification: EmailVerificationCodes, log_action: LogAction):
        self._verification = verification
        self._log_action = log_action

    def execute(self, email: str) -> str:
        """Devuelve el resultado para auditoría; la API responde igual en todos."""
        try:
            outcome = self._verification.resend(email)
        except Unavailable:
            self._log_action.execute("email_code_resend", "error", detalle=EMAIL_FAILED_DETAIL)
            raise
        self._log_action.execute("email_code_resend", outcome)
        return outcome
