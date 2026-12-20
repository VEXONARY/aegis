"""Usuarios de la app, con roles (admin | viewer)."""

from __future__ import annotations

import secrets
import threading
import time

import pyotp

import logging

from infrastructure.security import crypto, passwords as security
from infrastructure.persistence.postgres import database as db
from services import refresh_tokens

MAX_FAILED_ATTEMPTS = 8
LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 12
# Límite superior: PBKDF2 con contraseñas de megabytes es una vía de DoS.
MAX_PASSWORD_LENGTH = 256
# Fallos sumados desde cualquier IP contra una misma cuenta. Es alto a
# propósito: frena ataques distribuidos sin que un tercero pueda dejar fuera
# al dueño con unos pocos intentos.
ACCOUNT_MAX_FAILED_ATTEMPTS = 30
_ANY_IP = "*"

# Hash ficticio para igualar el tiempo de respuesta cuando la cuenta no
# existe: sin él, una respuesta más rápida revelaría qué usuarios existen.
_DUMMY_HASH: str | None = None

# Fallos de login por (usuario, IP). El bloqueo es por IP de origen para que un
# tercero no pueda dejar fuera de la cuenta a su dueño desde otra
# dirección (DoS por lockout). Vive en memoria: reiniciar el proceso lo limpia,
# lo cual es aceptable para un control anti fuerza bruta.
_login_failures: dict[tuple[str, str], list[float]] = {}
_login_lock = threading.Lock()


def _failure_key(username: str, ip: str | None) -> tuple[str, str]:
    return ((username or "").strip().lower(), (ip or "").strip())


class AppUserError(Exception):
    pass


def _dict(row) -> dict | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "rol": row["rol"],
        "activo": bool(row["activo"]),
        "created_at": row["created_at"],
        "totp_enabled": bool(row["totp_enabled"]),
        "email": row.get("email"),
        "phone": row.get("phone"),
        "email_verified": bool(row.get("email_verified", 1)),
    }


def _get_raw(user_id: int) -> dict | None:
    row = db.fetch_one("SELECT * FROM app_users WHERE id = ?", (user_id,))
    if row is None:
        return None
    return dict(row)


def username_taken(username: str) -> bool:
    """True si el usuario ya existe (sin distinguir mayúsculas)."""
    return db.fetch_one(
        "SELECT id FROM app_users WHERE lower(username) = lower(?)", ((username or "").strip(),)
    ) is not None


def create_app_user(
    username: str,
    password: str,
    rol: str = "admin",
    *,
    email: str | None = None,
    phone: str | None = None,
    email_verified: bool = True,
) -> int:
    username = (username or "").strip()
    rol = rol.strip() if rol.strip() else "admin"
    if not username:
        raise AppUserError("El nombre de usuario es obligatorio.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise AppUserError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if rol not in ("admin", "viewer"):
        raise AppUserError("Rol inválido (admin | viewer).")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AppUserError(f"La contraseña no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
    if username_taken(username):
        raise AppUserError("Ese nombre de usuario ya existe.")
    return db.execute(
        "INSERT INTO app_users (username, password_hash, rol, email, phone, email_verified) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (username, security.hash_password(password), rol, email, phone, int(email_verified)),
    )


def get_app_user(username: str) -> dict | None:
    return _dict(db.fetch_one("SELECT * FROM app_users WHERE username = ?", (username,)))


def get_app_user_by_id(user_id: int) -> dict | None:
    return _dict(db.fetch_one("SELECT * FROM app_users WHERE id = ?", (user_id,)))


def list_app_users() -> list[dict]:
    return [_dict(r) for r in db.fetch_all("SELECT * FROM app_users ORDER BY username")]


def looks_like_email(value: str) -> bool:
    value = (value or "").strip()
    local, at, domain = value.partition("@")
    return bool(at and local and "." in domain and not any(c.isspace() for c in value))


def _find_by_identifier(identifier: str):
    """Busca la cuenta por correo, sin distinguir mayúsculas.

    El login solo admite correo: un nombre de usuario nunca encuentra cuenta.
    """
    identifier = (identifier or "").strip()
    if not looks_like_email(identifier):
        return None
    return db.fetch_one("SELECT * FROM app_users WHERE lower(email) = lower(?)", (identifier,))


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = security.hash_password(secrets.token_urlsafe(16))
    return _DUMMY_HASH


def lockout_key(identifier: str) -> str:
    """Clave del contador de fallos: el usuario real si existe.

    Así el contador no depende de mayúsculas ni de cómo se escriba el correo.
    """
    row = _find_by_identifier(identifier)
    if row is not None:
        return row["username"].lower()
    return (identifier or "").strip().lower()


def authenticate(identifier: str, password: str) -> dict | None:
    """Valida correo + contraseña. No comprueba si el correo está verificado."""
    if not password or len(password) > MAX_PASSWORD_LENGTH:
        return None
    row = _find_by_identifier(identifier)
    if row is None or not row["activo"]:
        security.verify_password(password, _dummy_hash())
        return None
    if not security.verify_password(password, row["password_hash"]):
        return None
    # Migración progresiva: si el hash usa menos iteraciones que las actuales,
    # se recalcula al vuelo con el estándar y se actualiza en la BD.
    if security.needs_rehash(row["password_hash"]):
        db.execute(
            "UPDATE app_users SET password_hash = ? WHERE id = ?",
            (security.hash_password(password), row["id"]),
        )
    return _dict(row)


def get_lock_seconds(username: str, ip: str | None = None) -> int:
    """Segundos restantes de bloqueo para (usuario, IP) (0 si no está bloqueado).

    Solo se bloquea la combinación usuario + IP de origen: un atacante no puede
    dejar fuera al dueño de la cuenta desde otra dirección.
    """
    window = LOCKOUT_MINUTES * 60
    now = time.time()
    remaining = 0
    with _login_lock:
        for key, limit in (
            (_failure_key(username, ip), MAX_FAILED_ATTEMPTS),
            (_failure_key(username, _ANY_IP), ACCOUNT_MAX_FAILED_ATTEMPTS),
        ):
            stamps = [t for t in _login_failures.get(key, []) if now - t < window]
            if len(stamps) < limit:
                if not stamps:
                    _login_failures.pop(key, None)
                continue
            _login_failures[key] = stamps
            remaining = max(remaining, int((max(stamps) + window) - now))
    return max(0, remaining)


def record_failed_login(username: str, ip: str | None = None) -> tuple[int, bool]:
    """Registra un intento fallido para (usuario, IP).

    Devuelve (intentos_en_ventana, se_bloqueó_ahora). No distingue si el
    usuario existe: el llamador responde igual en todos los casos.
    """
    key = _failure_key(username, ip)
    account_key = _failure_key(username, _ANY_IP)
    window = LOCKOUT_MINUTES * 60
    now = time.time()
    with _login_lock:
        _prune_failures_locked(now, window)
        stamps = [t for t in _login_failures.get(key, []) if now - t < window]
        stamps.append(now)
        _login_failures[key] = stamps
        account = [t for t in _login_failures.get(account_key, []) if now - t < window]
        account.append(now)
        _login_failures[account_key] = account
        attempts = len(stamps)
        return attempts, (attempts == MAX_FAILED_ATTEMPTS
                          or len(account) == ACCOUNT_MAX_FAILED_ATTEMPTS)


def reset_failed_logins(username: str, ip: str | None = None) -> None:
    with _login_lock:
        _login_failures.pop(_failure_key(username, ip), None)


def clear_failed_logins(username: str) -> None:
    """Quita los intentos fallidos de una cuenta desde todas las IP."""
    name = _failure_key(username, None)[0]
    with _login_lock:
        for key in [k for k in _login_failures if k[0] == name]:
            del _login_failures[key]


def _prune_failures_locked(now: float, window: float) -> None:
    if len(_login_failures) <= 5000:
        return
    for key in list(_login_failures):
        stamps = [t for t in _login_failures[key] if now - t < window]
        if stamps:
            _login_failures[key] = stamps
        else:
            del _login_failures[key]


def update_app_user(
    user_id: int,
    username: str | None = None,
    password: str | None = None,
    rol: str | None = None,
    activo: bool | None = None,
) -> None:
    current = db.fetch_one("SELECT * FROM app_users WHERE id = ?", (user_id,))
    if current is None:
        raise AppUserError("El usuario no existe.")
    new_username = (username or "").strip() or current["username"]
    if new_username != current["username"]:
        clash = db.fetch_one(
            "SELECT id FROM app_users WHERE username = ? AND id != ?",
            (new_username, user_id),
        )
        if clash is not None:
            raise AppUserError("Ese nombre de usuario ya existe.")
    new_rol = (rol or "").strip() or current["rol"]
    if new_rol not in ("admin", "viewer"):
        raise AppUserError("Rol inválido.")
    new_activo = 1 if activo is None else int(activo)
    # No permitir quedarse sin administradores: el último admin activo no
    # puede degradarse a viewer ni desactivarse a sí mismo (mismo criterio
    # que delete_app_user).
    if (
        current["rol"] == "admin"
        and bool(current["activo"])
        and (new_rol != "admin" or not new_activo)
    ):
        total = db.fetch_one(
            "SELECT COUNT(*) AS c FROM app_users WHERE rol = 'admin' AND activo = 1"
        )
        if total and total["c"] <= 1:
            raise AppUserError(
                "No se puede degradar o desactivar al último administrador activo."
            )
    password_changed = password is not None and bool(password.strip())
    if password_changed:
        if len(password.strip()) < MIN_PASSWORD_LENGTH:
            raise AppUserError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
        db.execute(
            "UPDATE app_users SET username = ?, password_hash = ?, rol = ?, activo = ?, "
            "failed_attempts = 0, locked_until = NULL WHERE id = ?",
            (new_username, security.hash_password(password.strip()), new_rol,
             new_activo, user_id),
        )
    else:
        db.execute(
            "UPDATE app_users SET username = ?, rol = ?, activo = ?, "
            "failed_attempts = 0, locked_until = NULL WHERE id = ?",
            (new_username, new_rol, new_activo, user_id),
        )
    # Una contraseña reseteada o una cuenta desactivada invalida de inmediato
    # todas sus sesiones, sin esperar a la próxima rotación del refresh.
    if password_changed or not new_activo:
        refresh_tokens.refresh_store.revoke_user_sessions(user_id)


def delete_app_user(user_id: int) -> None:
    total = db.fetch_one("SELECT COUNT(*) AS c FROM app_users WHERE rol = 'admin' AND activo = 1")
    user = db.fetch_one("SELECT rol, activo FROM app_users WHERE id = ?", (user_id,))
    if user and user["rol"] == "admin" and total and total["c"] <= 1:
        raise AppUserError("No se puede eliminar el último administrador activo.")
    db.execute("DELETE FROM app_users WHERE id = ?", (user_id,))


def count_app_users() -> int:
    row = db.fetch_one("SELECT COUNT(*) AS c FROM app_users")
    return row["c"] if row else 0


# ---------------------------------------------------------------------------
# TOTP (second-factor authentication)
# ---------------------------------------------------------------------------

TOTP_ISSUER = "Backups Supabase"

# Los secretos TOTP se guardan cifrados con ENCRYPTION_KEY (Fernet): quien lea
# la base no puede generar los códigos de 2FA. Los tokens Fernet empiezan por
# «gAAAA»; un secreto base32 en claro (formato antiguo) nunca lo hace.
_FERNET_PREFIX = "gAAAA"


def _seal(secret: str) -> str:
    return crypto.encrypt(secret)


def _open(stored: str | None) -> str | None:
    """Devuelve el secreto en claro, o None si no hay o no se puede descifrar."""
    if not stored:
        return None
    if not stored.startswith(_FERNET_PREFIX):
        return stored  # formato antiguo en claro; encrypt_legacy_totp_secrets lo cifra
    try:
        return crypto.decrypt(stored)
    except ValueError:
        logging.getLogger("security").error(
            "No se pudo descifrar un secreto TOTP: ¿cambió ENCRYPTION_KEY?"
        )
        return None


def encrypt_legacy_totp_secrets() -> int:
    """Cifra los secretos TOTP guardados en claro. Devuelve cuántas cuentas cambió."""
    changed = 0
    rows = db.fetch_all(
        "SELECT id, totp_secret, totp_pending_secret FROM app_users "
        "WHERE totp_secret IS NOT NULL OR totp_pending_secret IS NOT NULL"
    )
    for row in rows:
        updates = {}
        for column in ("totp_secret", "totp_pending_secret"):
            value = row[column]
            if value and not value.startswith(_FERNET_PREFIX):
                updates[column] = _seal(value)
        if updates:
            assignments = ", ".join(f"{column} = ?" for column in updates)
            db.execute(f"UPDATE app_users SET {assignments} WHERE id = ?",
                       (*updates.values(), row["id"]))
            changed += 1
    return changed


def totp_enabled_for(user_id: int) -> bool:
    row = db.fetch_one("SELECT totp_enabled FROM app_users WHERE id = ?", (user_id,))
    return bool(row and row["totp_enabled"])


def generate_totp_secret(user_id: int, code: str | None = None) -> dict:
    """Genera (y guarda pendiente de confirmación) un secreto TOTP para un usuario.

    Nunca desactiva un 2FA ya activo de forma silenciosa: si la cuenta ya
    tiene TOTP habilitado se exige el código actual, y el secreto nuevo queda
    en `totp_pending_secret` sin tocar el secreto en uso hasta el `confirm`.
    Así una sesión capturada sin pasar el 2FA no puede apagar la verificación
    de otro usuario, y quien re-registra su dispositivo no se queda sin factor.
    """
    user = _get_raw(user_id)
    if user is None:
        raise AppUserError("El usuario no existe.")
    if user.get("totp_enabled"):
        if not _totp_valid(_open(user.get("totp_secret")) or "", code or ""):
            raise AppUserError("El código TOTP actual es incorrecto o ha caducado.")
    secret = pyotp.random_base32()
    db.execute("UPDATE app_users SET totp_pending_secret = ? WHERE id = ?",
               (_seal(secret), user_id))
    otpauth = pyotp.totp.TOTP(secret).provisioning_uri(
        name=user["username"], issuer_name=TOTP_ISSUER
    )
    return {"secret": secret, "otpauth_url": otpauth}


def confirm_totp(user_id: int, code: str) -> None:
    """Valida el código contra el secreto pendiente y activa el 2FA."""
    user = _get_raw(user_id)
    if user is None:
        raise AppUserError("El usuario no existe.")
    pending = _open(user.get("totp_pending_secret"))
    if not pending:
        raise AppUserError("No hay un secreto TOTP pendiente de confirmar.")
    if not _totp_valid(pending, code):
        raise AppUserError("El código TOTP es incorrecto o ha caducado.")
    db.execute(
        "UPDATE app_users SET totp_secret = ?, totp_pending_secret = NULL, totp_enabled = 1 "
        "WHERE id = ?",
        (_seal(pending), user_id),
    )
    # Al activar el 2FA se revocan las sesiones abiertas antes de tenerlo:
    # una cookie de refresh robada deja de servir sin pasar el segundo factor.
    refresh_tokens.refresh_store.revoke_user_sessions(user_id)


def disable_totp(user_id: int, code: str) -> None:
    """Desactiva el 2FA. Requiere el código actual como confirmación."""
    user = _get_raw(user_id)
    if user is None:
        raise AppUserError("El usuario no existe.")
    if not user.get("totp_enabled"):
        raise AppUserError("El 2FA ya está desactivado para este usuario.")
    if not _totp_valid(_open(user["totp_secret"]) or "", code):
        raise AppUserError("El código TOTP es incorrecto o ha caducado.")
    db.execute("UPDATE app_users SET totp_secret = NULL, totp_enabled = 0 WHERE id = ?",
               (user_id,))


def verify_totp_code(user_id: int, code: str | None) -> bool:
    """Valida el código TOTP de un usuario (para el login de segundo paso)."""
    if not code:
        return False
    user = _get_raw(user_id)
    if user is None or not user.get("totp_enabled") or not user.get("totp_secret"):
        return False
    secret = _open(user["totp_secret"])
    return bool(secret) and _totp_valid(secret, code.strip())


def _totp_valid(secret: str, code: str) -> bool:
    try:
        return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
    except Exception:  # noqa: BLE001
        return False
