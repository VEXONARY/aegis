"""Fachada temporal: se elimina en la Task 9.

Usuarios de la app, con roles (admin | viewer). Mantiene la API vieja y
delega en AppModule (repositorio, bloqueo de login y casos de uso).
"""

from __future__ import annotations

from modules.identity.application.use_cases.authenticate import lockout_key as _lockout_key
from modules.identity.domain.rules import (  # noqa: F401  (reexportadas)
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    looks_like_email,
)
from modules.identity.infrastructure.login_lockout import (  # noqa: F401  (reexportadas)
    ACCOUNT_MAX_FAILED_ATTEMPTS,
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
)
from modules.identity.infrastructure.totp import TOTP_ISSUER  # noqa: F401  (reexportada)
from modules.identity.presentation import presenters
from services._composition import get_app_module
from shared.domain.errors import InvalidInput


class AppUserError(InvalidInput):
    pass


def _dict(user) -> dict | None:
    return None if user is None else presenters.app_user(user)


def create_app_user(
    username: str,
    password: str,
    rol: str = "admin",
    *,
    email: str | None = None,
    phone: str | None = None,
    email_verified: bool = True,
) -> int:
    c = get_app_module().identity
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
    return _dict(get_app_module().identity.users.get_by_username(username))


def get_app_user_by_id(user_id: int) -> dict | None:
    return _dict(get_app_module().identity.users.get_by_id(user_id))


def list_app_users() -> list[dict]:
    return [_dict(u) for u in get_app_module().identity.users.list_all()]


def lockout_key(identifier: str) -> str:
    """Clave del contador de fallos: el usuario real si existe."""
    return _lockout_key(get_app_module().identity.users, identifier)


def authenticate(identifier: str, password: str) -> dict | None:
    """Valida correo + contraseña. No comprueba si el correo está verificado."""
    return _dict(get_app_module().identity.authenticate.execute(identifier, password))


def get_lock_seconds(username: str, ip: str | None = None) -> int:
    """Segundos restantes de bloqueo para (usuario, IP) (0 si no está bloqueado)."""
    return get_app_module().identity.login_lockout.seconds_left(username, ip)


def record_failed_login(username: str, ip: str | None = None) -> tuple[int, bool]:
    """Registra un intento fallido para (usuario, IP): (intentos, se_bloqueó_ahora)."""
    return get_app_module().identity.login_lockout.record_failure(username, ip)


def reset_failed_logins(username: str, ip: str | None = None) -> None:
    get_app_module().identity.login_lockout.reset(username, ip)


def update_app_user(
    user_id: int,
    username: str | None = None,
    password: str | None = None,
    rol: str | None = None,
    activo: bool | None = None,
) -> None:
    c = get_app_module().identity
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
    c = get_app_module().identity
    total = c.users.count_active_admins()
    user = c.users.get_by_id(user_id)
    if user and user.rol == "admin" and total <= 1:
        raise AppUserError("No se puede eliminar el último administrador activo.")
    c.users.delete(user_id)


def count_app_users() -> int:
    return get_app_module().identity.users.count()


def verify_totp_code(user_id: int, code: str | None) -> bool:
    """Valida el código TOTP de un usuario (para el login de segundo paso)."""
    return get_app_module().identity.verify_totp.execute(user_id, code)


# ---------------------------------------------------------------------------
# TOTP (second-factor authentication)
# ---------------------------------------------------------------------------

def encrypt_legacy_totp_secrets() -> int:
    """Cifra los secretos TOTP guardados en claro. Devuelve cuántas cuentas cambió."""
    return get_app_module().identity.encrypt_legacy_totp.execute()


def totp_enabled_for(user_id: int) -> bool:
    user = get_app_module().identity.users.get_by_id(user_id)
    return bool(user and user.totp_enabled)


def generate_totp_secret(user_id: int, code: str | None = None) -> dict:
    """Genera (y guarda pendiente de confirmación) un secreto TOTP para un usuario."""
    try:
        return get_app_module().identity.totp_setup.execute(user_id, code)
    except InvalidInput as exc:
        raise AppUserError(exc.message) from None


def confirm_totp(user_id: int, code: str) -> None:
    """Valida el código contra el secreto pendiente y activa el 2FA."""
    try:
        get_app_module().identity.totp_confirm.execute(user_id, code)
    except InvalidInput as exc:
        raise AppUserError(exc.message) from None


def disable_totp(user_id: int, code: str) -> None:
    """Desactiva el 2FA. Requiere el código actual como confirmación."""
    try:
        get_app_module().identity.totp_disable.execute(user_id, code)
    except InvalidInput as exc:
        raise AppUserError(exc.message) from None
