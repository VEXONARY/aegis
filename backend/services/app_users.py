"""Fachada temporal: se elimina en la Task 8.

Usuarios de la app, con roles (admin | viewer). Mantiene la API vieja y
delega en el contenedor (repositorio, bloqueo de login y casos de uso).
"""

from __future__ import annotations

import logging

import pyotp

from application.identity.authenticate import lockout_key as _lockout_key
from bootstrap.container import get_container
from domain.identity.rules import (  # noqa: F401  (reexportadas)
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    looks_like_email,
)
from domain.shared.errors import InvalidInput
from infrastructure.persistence.postgres import database as db
from infrastructure.security import crypto
from infrastructure.security.login_lockout import (  # noqa: F401  (reexportadas)
    ACCOUNT_MAX_FAILED_ATTEMPTS,
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
)
from presentation.http import presenters
from services import refresh_tokens


class AppUserError(InvalidInput):
    pass


def _dict(user) -> dict | None:
    return None if user is None else presenters.app_user(user)


def _get_raw(user_id: int) -> dict | None:
    row = db.fetch_one("SELECT * FROM app_users WHERE id = ?", (user_id,))
    if row is None:
        return None
    return dict(row)


def username_taken(username: str) -> bool:
    """True si el usuario ya existe (sin distinguir mayúsculas)."""
    return get_container().users.username_taken(username)


def create_app_user(
    username: str,
    password: str,
    rol: str = "admin",
    *,
    email: str | None = None,
    phone: str | None = None,
    email_verified: bool = True,
) -> int:
    c = get_container()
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
    if c.users.username_taken(username):
        raise AppUserError("Ese nombre de usuario ya existe.")
    return c.users.add(username, c.password_hasher.hash(password), rol, email, phone,
                       email_verified)


def get_app_user(username: str) -> dict | None:
    return _dict(get_container().users.get_by_username(username))


def get_app_user_by_id(user_id: int) -> dict | None:
    return _dict(get_container().users.get_by_id(user_id))


def list_app_users() -> list[dict]:
    return [_dict(u) for u in get_container().users.list_all()]


def lockout_key(identifier: str) -> str:
    """Clave del contador de fallos: el usuario real si existe."""
    return _lockout_key(get_container().users, identifier)


def authenticate(identifier: str, password: str) -> dict | None:
    """Valida correo + contraseña. No comprueba si el correo está verificado."""
    return _dict(get_container().authenticate.execute(identifier, password))


def get_lock_seconds(username: str, ip: str | None = None) -> int:
    """Segundos restantes de bloqueo para (usuario, IP) (0 si no está bloqueado)."""
    return get_container().login_lockout.seconds_left(username, ip)


def record_failed_login(username: str, ip: str | None = None) -> tuple[int, bool]:
    """Registra un intento fallido para (usuario, IP): (intentos, se_bloqueó_ahora)."""
    return get_container().login_lockout.record_failure(username, ip)


def reset_failed_logins(username: str, ip: str | None = None) -> None:
    get_container().login_lockout.reset(username, ip)


def clear_failed_logins(username: str) -> None:
    """Quita los intentos fallidos de una cuenta desde todas las IP."""
    get_container().login_lockout.clear(username)


def update_app_user(
    user_id: int,
    username: str | None = None,
    password: str | None = None,
    rol: str | None = None,
    activo: bool | None = None,
) -> None:
    c = get_container()
    current = c.users.get_by_id(user_id)
    if current is None:
        raise AppUserError("El usuario no existe.")
    new_username = (username or "").strip() or current.username
    if new_username != current.username:
        if c.users.username_used_by_other(new_username, user_id):
            raise AppUserError("Ese nombre de usuario ya existe.")
    new_rol = (rol or "").strip() or current.rol
    if new_rol not in ("admin", "viewer"):
        raise AppUserError("Rol inválido.")
    new_activo = 1 if activo is None else int(activo)
    # No permitir quedarse sin administradores: el último admin activo no
    # puede degradarse a viewer ni desactivarse a sí mismo (mismo criterio
    # que delete_app_user).
    if (
        current.rol == "admin"
        and current.activo
        and (new_rol != "admin" or not new_activo)
    ):
        if c.users.count_active_admins() <= 1:
            raise AppUserError(
                "No se puede degradar o desactivar al último administrador activo."
            )
    password_changed = password is not None and bool(password.strip())
    new_hash = None
    if password_changed:
        if len(password.strip()) < MIN_PASSWORD_LENGTH:
            raise AppUserError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
        new_hash = c.password_hasher.hash(password.strip())
    c.users.update(user_id, new_username, new_rol, new_activo, new_hash)
    # Una contraseña reseteada o una cuenta desactivada invalida de inmediato
    # todas sus sesiones, sin esperar a la próxima rotación del refresh.
    if password_changed or not new_activo:
        c.refresh_sessions.revoke_user(user_id)


def delete_app_user(user_id: int) -> None:
    c = get_container()
    total = c.users.count_active_admins()
    user = c.users.get_by_id(user_id)
    if user and user.rol == "admin" and total <= 1:
        raise AppUserError("No se puede eliminar el último administrador activo.")
    c.users.delete(user_id)


def count_app_users() -> int:
    return get_container().users.count()


def verify_totp_code(user_id: int, code: str | None) -> bool:
    """Valida el código TOTP de un usuario (para el login de segundo paso)."""
    return get_container().verify_totp.execute(user_id, code)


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


def _totp_valid(secret: str, code: str) -> bool:
    try:
        return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
    except Exception:  # noqa: BLE001
        return False
