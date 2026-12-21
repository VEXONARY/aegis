"""Caso de uso: pedir un código para restablecer la contraseña.

Tras MAX_REQUESTS_BEFORE_BLOCK peticiones seguidas para un mismo correo, las
siguientes se rechazan durante BLOCK_MINUTES. Vale para cualquier correo,
exista o no la cuenta, así que no revela cuáles tienen cuenta; el correo se
guarda solo como hash HMAC.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from modules.audit.application.use_cases.log_action import LogAction
from modules.identity.application.one_time_codes import new_code, utc_now
from modules.identity.application.ports import Clock
from modules.identity.application.ports import (
    CodeHasher,
    EmailTemplates,
    PasswordResetStore,
    UserRepository,
)
from modules.identity.application.reset_codes import reset_account, reset_hash
from modules.identity.domain.entities import AppUser
from modules.identity.domain.rules import looks_like_email
from shared.application.ports import EmailSender
from shared.domain.errors import RateLimited, Unavailable

# Resultados para auditoría (la API responde igual en todos).
SENT = "sent"
THROTTLED = "throttled"
NO_ACCOUNT = "no_account"

log = logging.getLogger("security")


class RequestPasswordReset:
    def __init__(
        self,
        users: UserRepository,
        resets: PasswordResetStore,
        hasher: CodeHasher,
        sender: EmailSender,
        templates: EmailTemplates,
        clock: Clock,
        code_ttl_minutes: int,
        log_action: LogAction,
    ):
        self._users = users
        self._resets = resets
        self._hasher = hasher
        self._sender = sender
        self._templates = templates
        self._clock = clock
        self._ttl = code_ttl_minutes
        self._log_action = log_action

    def execute(self, email: str) -> tuple[str, Callable[[], None] | None]:
        """Prepara un código nuevo si la cuenta existe y no supera los límites.

        Devuelve (resultado, envío). El envío se hace aparte (en segundo plano en
        la API) para que la respuesta tarde lo mismo exista o no la cuenta. El
        resultado (SENT, THROTTLED o NO_ACCOUNT) solo se usa para auditoría.
        Lanza RateLimited si se pidieron demasiados códigos seguidos.
        """
        try:
            self._count_request(email)
        except RateLimited:
            self._log_action.execute("password_reset_request", "blocked")
            raise
        outcome, deliver = self._prepare(email)
        self._log_action.execute("password_reset_request", outcome)
        return outcome, deliver

    def _count_request(self, email: str) -> None:
        email = (email or "").strip()
        if not looks_like_email(email):
            return
        key = self._hasher.digest(f"password-reset-requests:{email.strip().lower()}")
        self._resets.count_request(key, utc_now(self._clock))

    def _prepare(self, email: str) -> tuple[str, Callable[[], None] | None]:
        user = reset_account(self._users, email)
        if user is None:
            return NO_ACCOUNT, None
        now = utc_now(self._clock)
        code = new_code()
        expires = now + timedelta(minutes=self._ttl)
        # El código nuevo reemplaza al anterior y reinicia los intentos.
        if not self._resets.rotate(user.id, reset_hash(self._hasher, user.id, code), expires, now):
            return THROTTLED, None
        return SENT, lambda: self._deliver_code(user, code)

    def _deliver_code(self, user: AppUser, code: str) -> None:
        subject, html, text = self._templates.password_reset_code(user.username, code, self._ttl)
        try:
            self._sender.send(user.email, user.username, subject, html, text)
        except Unavailable:
            log.error("No se pudo enviar el código para restablecer la contraseña.")
