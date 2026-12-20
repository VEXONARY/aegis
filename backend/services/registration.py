"""Alta de cuentas con correo verificado.

Orden de comprobaciones pensado para no revelar qué correos están
registrados: primero se valida el formato, después el usuario (que es
público por naturaleza y debe ser único) y, al final, el correo. Si el
correo ya existe, la respuesta es idéntica a la de un alta nueva y solo el
dueño del buzón recibe un aviso.
"""

from __future__ import annotations

import re
import threading
import time

from infrastructure.persistence.postgres import database as db
from infrastructure.config import EMAIL_PATTERN
from services import app_users, auth_emails, email_brevo, email_verification

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9._-]{3,32}")
PHONE_PATTERN = re.compile(r"\+?[0-9]{7,15}")
MAX_EMAIL_LENGTH = 254

# Avisos de «ya tienes una cuenta»: uno por correo y hora como mucho, para
# que el registro no sirva para inundar un buzón ajeno.
NOTICE_COOLDOWN_SECONDS = 3600
_notices: dict[str, float] = {}
_notices_lock = threading.Lock()


class RegistrationError(Exception):
    """Dato de registro no válido (400)."""


class UsernameTaken(RegistrationError):
    """El nombre de usuario ya está en uso (409)."""


class EmailUnavailable(Exception):
    """No se puede enviar correo ahora: Brevo no está configurado o falló (503)."""


# Resultados para auditoría (la API responde igual en todos).
CREATED = "created"
EMAIL_EXISTS = "email_exists"
PENDING_RESENT = "pending_resent"


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def normalize_phone(phone: str | None) -> str | None:
    raw = re.sub(r"[\s\-().]", "", phone or "")
    if not raw:
        return None
    if not PHONE_PATTERN.fullmatch(raw):
        raise RegistrationError("El celular debe tener entre 7 y 15 dígitos (puedes empezar con +).")
    return raw


def validate(username: str, email: str, password: str, phone: str | None) -> tuple[str, str, str | None]:
    username = (username or "").strip()
    email = normalize_email(email)
    if not username:
        raise RegistrationError("El nombre de usuario es obligatorio.")
    if not USERNAME_PATTERN.fullmatch(username):
        raise RegistrationError(
            "El nombre de usuario debe tener entre 3 y 32 caracteres: letras, números, "
            "punto, guion o guion bajo."
        )
    if not email:
        raise RegistrationError("El correo es obligatorio.")
    if len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.fullmatch(email):
        raise RegistrationError("Escribe un correo válido, por ejemplo ana@ejemplo.com.")
    if not password:
        raise RegistrationError("La contraseña es obligatoria.")
    if not app_users.MIN_PASSWORD_LENGTH <= len(password) <= app_users.MAX_PASSWORD_LENGTH:
        raise RegistrationError(
            f"La contraseña debe tener entre {app_users.MIN_PASSWORD_LENGTH} y "
            f"{app_users.MAX_PASSWORD_LENGTH} caracteres."
        )
    return username, email, normalize_phone(phone)


def register(username: str, email: str, password: str, phone: str | None = None) -> tuple[str, int | None]:
    """Registra una cuenta pendiente y envía el código. Devuelve (resultado, id)."""
    username, email, phone = validate(username, email, password, phone)
    if not email_brevo.is_configured():
        raise EmailUnavailable()

    email_verification.purge_stale_pending_accounts()

    if app_users.username_taken(username):
        raise UsernameTaken("Ese nombre de usuario no está disponible. Prueba con otro.")

    existing = db.fetch_one(
        "SELECT id, email_verified FROM app_users WHERE lower(email) = lower(?)", (email,)
    )
    if existing is not None:
        try:
            if existing["email_verified"]:
                _notify_owner(email)
                return EMAIL_EXISTS, existing["id"]
            # Cuenta pendiente: se reenvía su código sin tocar sus datos. Si se
            # sobrescribiera la contraseña, quien se adelantara podría quedarse
            # con la cuenta cuando el dueño confirmara el correo.
            email_verification.resend(email)
            return PENDING_RESENT, existing["id"]
        except email_brevo.EmailDeliveryError:
            raise EmailUnavailable() from None

    try:
        user_id = app_users.create_app_user(
            username, password, rol="admin", email=email, phone=phone, email_verified=False
        )
    except db.INTEGRITY_ERRORS:
        # Alta simultánea con el mismo usuario o correo.
        if app_users.username_taken(username):
            raise UsernameTaken("Ese nombre de usuario no está disponible. Prueba con otro.") from None
        return EMAIL_EXISTS, None
    user = {"id": user_id, "username": username, "email": email}
    try:
        email_verification.start(user)
    except email_brevo.EmailDeliveryError:
        # Sin correo no hay forma de activar la cuenta: se deshace el alta para
        # que la persona pueda reintentar con el mismo usuario.
        db.execute("DELETE FROM app_users WHERE id = ? AND email_verified = 0", (user_id,))
        raise EmailUnavailable() from None
    return CREATED, user_id


def _notify_owner(email: str) -> None:
    now = time.time()
    with _notices_lock:
        if now - _notices.get(email, 0) < NOTICE_COOLDOWN_SECONDS:
            return
        if len(_notices) > 5000:
            _notices.clear()
        _notices[email] = now
    subject, html, text = auth_emails.account_exists()
    email_brevo.deliver(email, "", subject, html, text)
