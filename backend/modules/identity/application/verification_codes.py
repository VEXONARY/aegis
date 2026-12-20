"""Códigos de verificación de correo: de un solo uso, con caducidad y límites.

`EmailVerificationCodes` es un colaborador compartido por los casos de uso
register, verify_email y resend_code; no es un caso de uso (tiene varios
métodos y no lo llama ningún controller).

- El código se guarda como HMAC-SHA256 con la clave del servidor y el id de
  la cuenta: quien lea la base no puede usarlo ni probarlo sin la clave.
- Se compara en tiempo constante (hmac.compare_digest).
- Los intentos y los límites de envío están en `modules.identity.domain.codes`.
"""

from __future__ import annotations

import hmac
from datetime import timedelta

from modules.identity.application.one_time_codes import new_code, utc_now
from modules.identity.application.ports import (
    Clock,
    CodeHasher,
    EmailCodeStore,
    EmailTemplates,
    UserRepository,
)
from modules.identity.domain.codes import PENDING_ACCOUNT_TTL_HOURS, is_well_formed
from modules.identity.domain.entities import AppUser
from shared.application.ports import EmailSender

# Resultados del reenvío (solo para auditoría: la API responde igual).
SENT = "sent"
THROTTLED = "throttled"
NOT_PENDING = "not_pending"


class EmailVerificationCodes:
    """Crea, reenvía y comprueba los códigos de verificación de correo."""

    def __init__(
        self,
        store: EmailCodeStore,
        users: UserRepository,
        hasher: CodeHasher,
        sender: EmailSender,
        templates: EmailTemplates,
        clock: Clock,
        code_ttl_minutes: int,
    ):
        self._store = store
        self._users = users
        self._hasher = hasher
        self._sender = sender
        self._templates = templates
        self._clock = clock
        self._ttl = code_ttl_minutes

    def _hash(self, user_id: int, code: str) -> str:
        return self._hasher.digest(f"email-verification:{user_id}:{code}")

    def _send(self, username: str, email: str, code: str) -> None:
        subject, html, text = self._templates.verification_code(username, code, self._ttl)
        self._sender.send(email, username, subject, html, text)

    def _pending_user(self, email: str) -> AppUser | None:
        user = self._users.find_by_email(email)
        if user is None or user.email_verified or not user.activo:
            return None
        return user

    def start(self, user_id: int, username: str, email: str) -> None:
        """Crea el primer código de una cuenta nueva y lo envía por correo."""
        code = new_code()
        expires = utc_now(self._clock) + timedelta(minutes=self._ttl)
        self._store.start(user_id, self._hash(user_id, code), expires)
        self._send(username, email, code)

    def resend(self, email: str) -> str:
        """Envía un código nuevo si la cuenta está pendiente y no supera los límites.

        Devuelve SENT, THROTTLED o NOT_PENDING. Lanza Unavailable si el
        correo no sale.
        """
        user = self._pending_user(email)
        if user is None:
            return NOT_PENDING
        now = utc_now(self._clock)
        code = new_code()
        expires = now + timedelta(minutes=self._ttl)
        # El código nuevo reemplaza al anterior y reinicia los intentos.
        if not self._store.rotate(user.id, self._hash(user.id, code), expires, now):
            return THROTTLED
        self._send(user.username, user.email, code)
        return SENT

    def verify(self, email: str, code: str) -> int | None:
        """Confirma el correo si el código es válido. Devuelve el id de la cuenta o None."""
        code = (code or "").strip()
        user = self._pending_user(email or "")
        if user is None or not is_well_formed(code):
            # Mismo trabajo que un intento real: el tiempo no revela si existe la cuenta.
            hmac.compare_digest(self._hash(0, code or "0"), "0" * 64)
            return None
        if not self._store.confirm(user.id, self._hash(user.id, code), utc_now(self._clock)):
            return None
        return user.id

    def purge_stale_pending_accounts(self) -> int:
        """Borra cuentas que nunca confirmaron su correo tras PENDING_ACCOUNT_TTL_HOURS.

        Así nadie puede reservar indefinidamente un usuario o un correo ajeno.
        """
        cutoff = utc_now(self._clock) - timedelta(hours=PENDING_ACCOUNT_TTL_HOURS)
        return self._store.purge_stale_pending_accounts(cutoff)
