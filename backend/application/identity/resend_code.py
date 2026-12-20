"""Caso de uso: reenviar el código de verificación (respuesta uniforme)."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from application.identity.email_verification import EmailVerification
from shared.domain.errors import Unavailable

EMAIL_FAILED_DETAIL = "no se pudo enviar el correo"


class ResendCode:
    def __init__(self, verification: EmailVerification, log_action: LogAction):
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
