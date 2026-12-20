"""Caso de uso: alta de cuentas con correo verificado.

Orden de comprobaciones: formato, usuario y, al final, correo. Usuario y
correo son únicos sin distinguir mayúsculas; si alguno ya tiene una cuenta
confirmada, el alta falla con 409 y un mensaje claro (decisión del usuario,
2026-12-20: antes el correo duplicado respondía igual que un alta nueva).
Un correo pendiente de confirmar no falla: se reenvía su código.
"""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.messages import EMAIL_FAILED_DETAIL
from modules.identity.application.ports import PasswordHasher, UserRepository
from modules.identity.application.verification_codes import EmailVerificationCodes
from modules.identity.domain.rules import validate_registration
from shared.application.ports import EMAIL_UNAVAILABLE, EmailSender
from shared.domain.errors import Conflict, Unavailable

USERNAME_TAKEN = "Ese nombre de usuario no está disponible. Prueba con otro."
EMAIL_TAKEN = "Ese correo ya tiene una cuenta. Inicia sesión o recupera tu contraseña."

# Resultados para auditoría.
CREATED = "created"
EMAIL_EXISTS = "email_exists"
PENDING_RESENT = "pending_resent"


class Register:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        verification: EmailVerificationCodes,
        sender: EmailSender,
        log_action: LogAction,
    ):
        self._users = users
        self._hasher = hasher
        self._verification = verification
        self._sender = sender
        self._log_action = log_action

    def execute(self, username: str, email: str, password: str, phone: str | None) -> str:
        """Registra una cuenta pendiente y envía el código. Devuelve el resultado
        (CREATED o PENDING_RESENT). Lanza Conflict si el usuario o el correo
        ya tienen una cuenta confirmada."""
        username, email, phone = validate_registration(username, email, password, phone)
        try:
            outcome, user_id = self._register(username, email, password, phone)
        except Unavailable:
            self._log_action.execute("account_register", "error", detalle=EMAIL_FAILED_DETAIL)
            raise
        if outcome == EMAIL_EXISTS:
            self._log_action.execute("account_register", EMAIL_EXISTS, app_user_id=user_id)
            raise Conflict(EMAIL_TAKEN)
        self._log_action.execute("account_register", "ok" if outcome == CREATED else outcome,
                                 app_user_id=user_id)
        return outcome

    def _register(self, username, email, password, phone) -> tuple[str, int | None]:
        if not self._sender.is_configured():
            raise Unavailable(EMAIL_UNAVAILABLE)

        self._verification.purge_stale_pending_accounts()

        if self._users.username_taken(username):
            raise Conflict(USERNAME_TAKEN)

        existing = self._users.find_by_email(email)
        if existing is not None:
            if existing.email_verified:
                return EMAIL_EXISTS, existing.id
            # Cuenta pendiente: se reenvía su código sin tocar sus datos. Si se
            # sobrescribiera la contraseña, quien se adelantara podría quedarse
            # con la cuenta cuando el dueño confirmara el correo.
            self._verification.resend(email)
            return PENDING_RESENT, existing.id

        try:
            user_id = self._users.add(username, self._hasher.hash(password), "admin", email,
                                      phone, False)
        except Conflict:
            # Alta simultánea con el mismo usuario o correo.
            if self._users.username_taken(username):
                raise Conflict(USERNAME_TAKEN) from None
            return EMAIL_EXISTS, None
        try:
            self._verification.start(user_id, username, email)
        except Unavailable:
            # Sin correo no hay forma de activar la cuenta: se deshace el alta para
            # que la persona pueda reintentar con el mismo usuario.
            self._users.delete_unverified(user_id)
            raise
        return CREATED, user_id
