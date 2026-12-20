"""Caso de uso: alta de cuentas con correo verificado.

Orden de comprobaciones pensado para no revelar qué correos están
registrados: primero se valida el formato, después el usuario (que es
público por naturaleza y debe ser único) y, al final, el correo. Si el
correo ya existe, la respuesta es idéntica a la de un alta nueva y solo el
dueño del buzón recibe un aviso.
"""

from __future__ import annotations

import threading

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.verification_codes import EmailVerificationCodes
from modules.identity.application.messages import EMAIL_FAILED_DETAIL
from modules.identity.application.ports import Clock
from shared.application.ports import EMAIL_UNAVAILABLE, EmailSender
from modules.identity.application.ports import EmailTemplates, PasswordHasher, UserRepository
from modules.identity.domain.rules import validate_registration
from shared.domain.errors import Conflict, Unavailable

USERNAME_TAKEN = "Ese nombre de usuario no está disponible. Prueba con otro."

# Resultados para auditoría (la API responde igual en todos).
CREATED = "created"
EMAIL_EXISTS = "email_exists"
PENDING_RESENT = "pending_resent"


class NoticeCooldown:
    """Avisos de «ya tienes una cuenta»: uno por correo y hora como mucho, para
    que el registro no sirva para inundar un buzón ajeno."""

    SECONDS = 3600
    MAX_TRACKED = 5000

    def __init__(self, clock: Clock):
        self._clock = clock
        self._sent: dict[str, float] = {}
        self._lock = threading.Lock()

    def allow(self, email: str) -> bool:
        now = self._clock.now()
        with self._lock:
            if now - self._sent.get(email, 0) < self.SECONDS:
                return False
            if len(self._sent) > self.MAX_TRACKED:
                self._sent.clear()
            self._sent[email] = now
            return True


class Register:
    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        verification: EmailVerificationCodes,
        sender: EmailSender,
        templates: EmailTemplates,
        notices: NoticeCooldown,
        log_action: LogAction,
    ):
        self._users = users
        self._hasher = hasher
        self._verification = verification
        self._sender = sender
        self._templates = templates
        self._notices = notices
        self._log_action = log_action

    def execute(self, username: str, email: str, password: str, phone: str | None) -> str:
        """Registra una cuenta pendiente y envía el código. Devuelve el resultado
        (CREATED, EMAIL_EXISTS o PENDING_RESENT) solo para auditoría."""
        username, email, phone = validate_registration(username, email, password, phone)
        try:
            outcome, user_id = self._register(username, email, password, phone)
        except Unavailable:
            self._log_action.execute("account_register", "error", detalle=EMAIL_FAILED_DETAIL)
            raise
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
                self._notify_owner(email)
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

    def _notify_owner(self, email: str) -> None:
        if not self._notices.allow(email):
            return
        subject, html, text = self._templates.account_exists()
        self._sender.send(email, "", subject, html, text)
