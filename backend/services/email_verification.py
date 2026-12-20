"""Códigos de verificación de correo: de un solo uso, con caducidad y límites.

- El código (6 dígitos) se guarda como HMAC-SHA256 con SESSION_SECRET y el id
  de la cuenta: quien lea la base no puede usarlo ni probarlo sin la clave.
- Se compara en tiempo constante (hmac.compare_digest).
- Cada código admite MAX_CODE_ATTEMPTS intentos; después hay que pedir otro.
- Entre envíos hay RESEND_COOLDOWN_SECONDS de espera y como mucho
  MAX_SENDS_PER_WINDOW envíos por cuenta cada SEND_WINDOW_HOURS horas.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from infrastructure.persistence.postgres import database as db
from infrastructure.config import settings
from services import auth_emails, email_brevo

CODE_DIGITS = 6
MAX_CODE_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_SENDS_PER_WINDOW = 5
SEND_WINDOW_HOURS = 24
PENDING_ACCOUNT_TTL_HOURS = 24

SENT = "sent"
THROTTLED = "throttled"
NOT_PENDING = "not_pending"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_code() -> str:
    return f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"


def hash_code(user_id: int, code: str) -> str:
    key = settings().session_secret.encode("utf-8")
    message = f"email-verification:{user_id}:{code}".encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _send(user: dict, code: str) -> None:
    subject, html, text = auth_emails.verification_code(
        user["username"], code, settings().email_code_ttl_minutes
    )
    email_brevo.deliver(user["email"], user["username"], subject, html, text)


def start(user: dict) -> None:
    """Crea el primer código de una cuenta nueva y lo envía por correo."""
    code = new_code()
    expires = _now() + timedelta(minutes=settings().email_code_ttl_minutes)
    db.execute(
        """INSERT INTO email_verifications (app_user_id, code_hash, expires_at)
           VALUES (?, ?, ?)
           ON CONFLICT (app_user_id) DO UPDATE SET code_hash = EXCLUDED.code_hash,
               expires_at = EXCLUDED.expires_at, attempts = 0""",
        (user["id"], hash_code(user["id"], code), expires),
    )
    _send(user, code)


def _pending_user(email: str) -> dict | None:
    row = db.fetch_one(
        "SELECT id, username, email FROM app_users "
        "WHERE lower(email) = lower(?) AND email_verified = 0 AND activo = 1",
        (email,),
    )
    return dict(row) if row else None


def resend(email: str) -> str:
    """Envía un código nuevo si la cuenta está pendiente y no supera los límites.

    Devuelve SENT, THROTTLED o NOT_PENDING (solo para auditoría: la API
    responde igual en los tres casos).
    """
    user = _pending_user(email)
    if user is None:
        return NOT_PENDING
    now = _now()
    code = new_code()
    expires = now + timedelta(minutes=settings().email_code_ttl_minutes)
    window = timedelta(hours=SEND_WINDOW_HOURS)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM email_verifications WHERE app_user_id = ? FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO email_verifications (app_user_id, code_hash, expires_at) "
                "VALUES (?, ?, ?)",
                (user["id"], hash_code(user["id"], code), expires),
            )
        else:
            if now - row["last_sent_at"] < timedelta(seconds=RESEND_COOLDOWN_SECONDS):
                return THROTTLED
            window_started = row["window_started_at"]
            send_count = row["send_count"]
            if now - window_started >= window:
                window_started, send_count = now, 0
            if send_count >= MAX_SENDS_PER_WINDOW:
                return THROTTLED
            # El código nuevo reemplaza al anterior y reinicia los intentos.
            conn.execute(
                """UPDATE email_verifications
                   SET code_hash = ?, expires_at = ?, attempts = 0,
                       send_count = ?, window_started_at = ?, last_sent_at = ?
                   WHERE app_user_id = ?""",
                (hash_code(user["id"], code), expires, send_count + 1,
                 window_started, now, user["id"]),
            )
    _send(user, code)
    return SENT


def verify(email: str, code: str) -> int | None:
    """Confirma el correo si el código es válido. Devuelve el id de la cuenta o None."""
    code = (code or "").strip()
    user = _pending_user(email or "")
    if user is None or not code.isdigit() or len(code) != CODE_DIGITS:
        # Mismo trabajo que un intento real: el tiempo no revela si existe la cuenta.
        hmac.compare_digest(hash_code(0, code or "0"), "0" * 64)
        return None
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM email_verifications WHERE app_user_id = ? FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if row is None:
            return None
        valid = hmac.compare_digest(hash_code(user["id"], code), row["code_hash"])
        usable = row["attempts"] < MAX_CODE_ATTEMPTS and row["expires_at"] > _now()
        if not (valid and usable):
            conn.execute(
                "UPDATE email_verifications SET attempts = attempts + 1 WHERE app_user_id = ?",
                (user["id"],),
            )
            return None
        conn.execute(
            "UPDATE app_users SET email_verified = 1, email_verified_at = now() WHERE id = ?",
            (user["id"],),
        )
        conn.execute("DELETE FROM email_verifications WHERE app_user_id = ?", (user["id"],))
    return user["id"]


def purge_stale_pending_accounts() -> int:
    """Borra cuentas que nunca confirmaron su correo tras PENDING_ACCOUNT_TTL_HOURS.

    Así nadie puede reservar indefinidamente un usuario o un correo ajeno.
    """
    cutoff = _now() - timedelta(hours=PENDING_ACCOUNT_TTL_HOURS)
    with db.connect() as conn:
        rows = conn.execute(
            """DELETE FROM app_users u USING email_verifications v
               WHERE v.app_user_id = u.id AND u.email_verified = 0 AND v.created_at < ?
               RETURNING u.id""",
            (cutoff,),
        ).fetchall()
    return len(rows)
