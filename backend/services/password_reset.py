"""Restablecer la contraseña con un código enviado por correo.

- Solo cuentas activas con el correo confirmado reciben el código.
- El código (6 dígitos) se guarda como HMAC-SHA256 con SESSION_SECRET, el id
  de la cuenta y un propósito propio: no sirve como código de verificación.
- Se compara en tiempo constante, admite MAX_CODE_ATTEMPTS intentos, vence a
  los EMAIL_CODE_TTL_MINUTES y solo sirve una vez.
- Entre envíos hay RESEND_COOLDOWN_SECONDS de espera y como mucho
  MAX_SENDS_PER_WINDOW envíos por cuenta cada SEND_WINDOW_HOURS horas.
- Al cambiar la contraseña se cierran todas las sesiones, se quita el bloqueo
  por intentos fallidos y se avisa al dueño por correo.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from core import db, security
from core.config import settings
from services import app_users, auth_emails, email_brevo, refresh_tokens
from services.email_verification import CODE_DIGITS, new_code

MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_SENDS_PER_WINDOW = 5
SEND_WINDOW_HOURS = 24

SENT = "sent"
THROTTLED = "throttled"
NO_ACCOUNT = "no_account"

log = logging.getLogger("security")


class PasswordResetError(ValueError):
    """La contraseña nueva no es válida (el código no se gasta)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_code(user_id: int, code: str) -> str:
    key = settings().session_secret.encode("utf-8")
    message = f"password-reset:{user_id}:{code}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _account(email: str) -> dict | None:
    email = (email or "").strip()
    if not app_users.looks_like_email(email):
        return None
    row = db.fetch_one(
        "SELECT id, username, email FROM app_users "
        "WHERE lower(email) = lower(?) AND email_verified = 1 AND activo = 1",
        (email,),
    )
    return dict(row) if row else None


def _deliver_code(user: dict, code: str) -> None:
    subject, html, text = auth_emails.password_reset_code(
        user["username"], code, settings().email_code_ttl_minutes
    )
    try:
        email_brevo.deliver(user["email"], user["username"], subject, html, text)
    except email_brevo.EmailDeliveryError:
        log.error("No se pudo enviar el código para restablecer la contraseña.")


def request(email: str) -> tuple[str, Callable[[], None] | None]:
    """Prepara un código nuevo si la cuenta existe y no supera los límites.

    Devuelve (resultado, envío). El envío se hace aparte (en segundo plano en
    la API) para que la respuesta tarde lo mismo exista o no la cuenta. El
    resultado (SENT, THROTTLED o NO_ACCOUNT) solo se usa para auditoría.
    """
    user = _account(email)
    if user is None:
        return NO_ACCOUNT, None
    now = _now()
    code = new_code()
    expires = now + timedelta(minutes=settings().email_code_ttl_minutes)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE app_user_id = ? FOR UPDATE", (user["id"],)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO password_resets (app_user_id, code_hash, expires_at) VALUES (?, ?, ?)",
                (user["id"], hash_code(user["id"], code), expires),
            )
        else:
            if now - row["last_sent_at"] < timedelta(seconds=RESEND_COOLDOWN_SECONDS):
                return THROTTLED, None
            window_started, send_count = row["window_started_at"], row["send_count"]
            if now - window_started >= timedelta(hours=SEND_WINDOW_HOURS):
                window_started, send_count = now, 0
            if send_count >= MAX_SENDS_PER_WINDOW:
                return THROTTLED, None
            # El código nuevo reemplaza al anterior y reinicia los intentos.
            conn.execute(
                """UPDATE password_resets
                   SET code_hash = ?, expires_at = ?, attempts = 0,
                       send_count = ?, window_started_at = ?, last_sent_at = ?
                   WHERE app_user_id = ?""",
                (hash_code(user["id"], code), expires, send_count + 1,
                 window_started, now, user["id"]),
            )
    return SENT, lambda: _deliver_code(user, code)


def _validate_password(password: str) -> None:
    if len(password or "") < app_users.MIN_PASSWORD_LENGTH:
        raise PasswordResetError(
            f"La contraseña debe tener al menos {app_users.MIN_PASSWORD_LENGTH} caracteres."
        )
    if len(password) > app_users.MAX_PASSWORD_LENGTH:
        raise PasswordResetError(
            f"La contraseña no puede superar {app_users.MAX_PASSWORD_LENGTH} caracteres."
        )


def _code_matches(conn, user_id: int, code: str) -> bool:
    """Comprueba el código dentro de una transacción; un fallo gasta un intento."""
    row = conn.execute(
        "SELECT * FROM password_resets WHERE app_user_id = ? FOR UPDATE", (user_id,)
    ).fetchone()
    if row is None:
        return False
    valid = hmac.compare_digest(hash_code(user_id, code), row["code_hash"])
    usable = row["attempts"] < MAX_CODE_ATTEMPTS and row["expires_at"] > _now()
    if valid and usable:
        return True
    conn.execute(
        "UPDATE password_resets SET attempts = attempts + 1 WHERE app_user_id = ?", (user_id,)
    )
    return False


def _user_for_code(email: str, code: str) -> dict | None:
    code = (code or "").strip()
    user = _account(email)
    if user is None or not code.isdigit() or len(code) != CODE_DIGITS:
        # Mismo trabajo que un intento real: el tiempo no revela si existe la cuenta.
        hmac.compare_digest(hash_code(0, code or "0"), "0" * 64)
        return None
    return user


def check(email: str, code: str) -> int | None:
    """Comprueba el código sin gastarlo (paso 1 de la app). Devuelve el id o None.

    Un código incorrecto cuenta como intento: comprobar y cambiar comparten
    el mismo límite de MAX_CODE_ATTEMPTS.
    """
    code = (code or "").strip()
    user = _user_for_code(email, code)
    if user is None:
        return None
    with db.connect() as conn:
        return user["id"] if _code_matches(conn, user["id"], code) else None


def reset(email: str, code: str, new_password: str) -> int | None:
    """Cambia la contraseña si el código es válido. Devuelve el id o None.

    Lanza PasswordResetError si la contraseña nueva no es válida; en ese caso
    el código no cuenta como intento.
    """
    _validate_password(new_password)
    code = (code or "").strip()
    user = _user_for_code(email, code)
    if user is None:
        return None
    password_hash = security.hash_password(new_password)
    with db.connect() as conn:
        if not _code_matches(conn, user["id"], code):
            return None
        conn.execute("UPDATE app_users SET password_hash = ? WHERE id = ?",
                     (password_hash, user["id"]))
        conn.execute("DELETE FROM password_resets WHERE app_user_id = ?", (user["id"],))
    refresh_tokens.refresh_store.revoke_user_sessions(user["id"])
    app_users.clear_failed_logins(user["username"])
    subject, html, text = auth_emails.password_changed(user["username"])
    try:
        email_brevo.deliver(user["email"], user["username"], subject, html, text)
    except email_brevo.EmailDeliveryError:
        log.error("No se pudo enviar el aviso de contraseña cambiada.")
    return user["id"]


def purge_expired() -> int:
    """Borra códigos vencidos hace más de un día."""
    cutoff = _now() - timedelta(hours=SEND_WINDOW_HOURS)
    with db.connect() as conn:
        rows = conn.execute(
            "DELETE FROM password_resets WHERE expires_at < ? AND window_started_at < ? "
            "RETURNING app_user_id",
            (cutoff, cutoff),
        ).fetchall()
    return len(rows)
