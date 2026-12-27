"""Atajos para preparar y consultar datos en las pruebas sin pasar por HTTP.

Usan los casos de uso que exporta AppModule y, para lo que no tiene caso de
uso (crear usuarios a mano, leer proyectos sin propietario...), los
repositorios PostgreSQL directamente. Devuelven dicts como la API y lanzan
`InvalidInput` con el mensaje de dominio. No los usa el código de producción.
"""

from __future__ import annotations

from app_module import get_app_module
from modules.accounts.presentation import presenters as accounts_presenters
from modules.audit.infrastructure.audit_repository import PostgresAuditRepository
from modules.audit.presentation import presenters as audit_presenters
from modules.backups.infrastructure.backup_history_repository import (
    PostgresBackupHistoryRepository,
)
from modules.identity.domain.rules import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from modules.identity.application.use_cases.authenticate import lockout_key as _lockout_key
from modules.identity.infrastructure.login_lockout import (  # noqa: F401  (las usan las pruebas)
    ACCOUNT_MAX_FAILED_ATTEMPTS,
    MAX_FAILED_ATTEMPTS,
)
from modules.identity.infrastructure.passwords import Pbkdf2PasswordHasher
from modules.identity.infrastructure.refresh_sessions_repository import (
    PostgresRefreshSessionRepository,
)
from modules.identity.infrastructure.users_repository import PostgresUserRepository
from modules.identity.presentation import presenters as identity_presenters
from modules.projects.domain import rules as project_rules
from modules.projects.domain.rules import MAX_SLUG_LENGTH, slugify  # noqa: F401  (las usan las pruebas)
from modules.projects.infrastructure.cron import ApschedulerCronValidator
from modules.projects.infrastructure.projects_repository import PostgresProjectRepository
from modules.projects.presentation import presenters as projects_presenters
from shared.domain.errors import InvalidInput, NotFound
from shared.infrastructure import database as db
from shared.infrastructure.secret_cipher import FernetSecretCipher

AccountError = InvalidInput
ProjectError = InvalidInput


# --- Usuarios ----------------------------------------------------------------

def create_app_user(
    username: str,
    password: str,
    rol: str = "admin",
    *,
    email: str | None = None,
    phone: str | None = None,
    email_verified: bool = True,
) -> int:
    """Crea un usuario como lo haría un administrador (sin registro ni correo)."""
    users = PostgresUserRepository()
    username = (username or "").strip()
    rol = rol.strip() if rol.strip() else "admin"
    if not username:
        raise InvalidInput("El nombre de usuario es obligatorio.")
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
    if rol not in ("admin", "viewer"):
        raise InvalidInput("Rol inválido (admin | viewer).")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidInput(f"La contraseña no puede superar {MAX_PASSWORD_LENGTH} caracteres.")
    if users.username_taken(username):
        raise InvalidInput("Ese nombre de usuario ya existe.")
    user_id = users.add(username, Pbkdf2PasswordHasher().hash(password), rol)
    db.execute(
        "UPDATE app_users SET email = ?, phone = ?, email_verified = ? WHERE id = ?",
        (email, phone, int(email_verified), user_id),
    )
    return user_id


def get_app_user_by_id(user_id: int) -> dict | None:
    user = PostgresUserRepository().get_by_id(user_id)
    return None if user is None else identity_presenters.app_user(user)


def update_app_user(
    user_id: int,
    password: str | None = None,
    rol: str | None = None,
    activo: bool | None = None,
) -> None:
    """Cambia contraseña, rol o estado. Como en producción, una contraseña nueva
    o una cuenta desactivada revoca todas sus sesiones."""
    current = PostgresUserRepository().get_by_id(user_id)
    new_activo = 1 if activo is None else int(activo)
    db.execute(
        "UPDATE app_users SET rol = ?, activo = ?, failed_attempts = 0, locked_until = NULL "
        "WHERE id = ?",
        (rol or current.rol, new_activo, user_id),
    )
    if password:
        db.execute("UPDATE app_users SET password_hash = ? WHERE id = ?",
                   (Pbkdf2PasswordHasher().hash(password), user_id))
    if password or not new_activo:
        PostgresRefreshSessionRepository().revoke_user(user_id)


def delete_app_user(user_id: int) -> None:
    db.execute("DELETE FROM app_users WHERE id = ?", (user_id,))


def lockout_key(identifier: str) -> str:
    return _lockout_key(PostgresUserRepository(), identifier)


def authenticate(identifier: str, password: str) -> dict | None:
    user = get_app_module().identity.authenticate.execute(identifier, password)
    return None if user is None else identity_presenters.app_user(user)


def get_lock_seconds(username: str, ip: str | None = None) -> int:
    return get_app_module().identity.login_lockout.seconds_left(username, ip)


def record_failed_login(username: str, ip: str | None = None) -> tuple[int, bool]:
    return get_app_module().identity.login_lockout.record_failure(username, ip)


def reset_failed_logins(username: str, ip: str | None = None) -> None:
    get_app_module().identity.login_lockout.reset(username, ip)


def verify_totp_code(user_id: int, code: str | None) -> bool:
    return get_app_module().identity.verify_totp.execute(user_id, code)


def generate_totp_secret(user_id: int, code: str | None = None) -> dict:
    return get_app_module().identity.totp_setup.execute(user_id, code)


def confirm_totp(user_id: int, code: str) -> None:
    get_app_module().identity.totp_confirm.execute(user_id, code)


def encrypt_legacy_totp_secrets() -> int:
    return get_app_module().identity.encrypt_legacy_totp.execute()


def totp_enabled_for(user_id: int) -> bool:
    user = PostgresUserRepository().get_by_id(user_id)
    return bool(user and user.totp_enabled)


def purge_expired_sessions() -> int:
    return get_app_module().identity.purge_sessions.execute()


# --- Cuentas -----------------------------------------------------------------

def create_account(
    nombre: str, pat: str, provider: str = "supabase", owner_user_id: int | None = None
) -> int:
    return get_app_module().accounts.create_account.execute(nombre, pat, provider, owner_user_id)


def get_account(account_id: int, owner_user_id: int | None = None) -> dict | None:
    try:
        account = get_app_module().accounts.get_account.execute(account_id, owner_user_id)
    except NotFound:
        return None
    return accounts_presenters.account(account)


def list_accounts(owner_user_id: int | None = None) -> list[dict]:
    accounts = get_app_module().accounts.list_accounts.execute(owner_user_id)
    return [accounts_presenters.account(a) for a in accounts]


def ensure_default_group(owner_user_id: int | None = None) -> int:
    return get_app_module().accounts.ensure_default_group.execute(owner_user_id)


# --- Proyectos ---------------------------------------------------------------

def create_project(
    slug: str,
    nombre: str,
    account_id: int | None,
    connection: str,
    project_ref: str = "",
    schedule: str | None = None,
    provider: str | None = None,
    backup_options=None,
    owner_user_id: int | None = None,
) -> int:
    return get_app_module().projects.create_project.execute(
        slug, nombre, account_id, connection, project_ref, schedule, provider,
        backup_options, owner_user_id,
    )


def get_project(
    project_id: int, include_secret: bool = False, owner_user_id: int | None = None
) -> dict | None:
    """El proyecto como lo devuelve la API; con `include_secret`, también la
    conexión en claro (`connection_plain`)."""
    repository = PostgresProjectRepository(FernetSecretCipher())
    project = repository.get(project_id, owner_user_id)
    if project is None:
        return None
    data = projects_presenters.project(project)
    if include_secret:
        plain = repository.get_connection(project_id, owner_user_id)
        data["connection_masked"] = plain
        data["connection_plain"] = plain
    return data


def get_by_slug(slug: str) -> dict | None:
    project = PostgresProjectRepository(FernetSecretCipher()).get_by_slug(slug)
    return projects_presenters.project(project) if project is not None else None


def list_projects(
    only_active: bool = True, provider: str | None = None, owner_user_id: int | None = None
) -> list[dict]:
    if provider:
        provider = project_rules.validate_provider(provider)
    projects = PostgresProjectRepository(FernetSecretCipher()).list(only_active, provider, owner_user_id)
    return [projects_presenters.project(p) for p in projects]


def update_project(
    project_id: int,
    slug: str | None = None,
    nombre: str | None = None,
    account_id: int | None = None,
    connection: str | None = None,
    project_ref: str | None = None,
    activo: bool | None = None,
    schedule: str | None = None,
    provider: str | None = None,
    backup_options=None,
    owner_user_id: int | None = None,
) -> None:
    get_app_module().projects.update_project.execute(
        project_id, slug, nombre, account_id, connection, project_ref, activo, schedule,
        provider, backup_options, owner_user_id,
    )


def delete_project(project_id: int, owner_user_id: int | None = None) -> None:
    try:
        get_app_module().projects.delete_project.execute(project_id, owner_user_id)
    except NotFound:
        raise ProjectError("El proyecto no existe.") from None


def restore_project(project_id: int, slug: str | None = None, owner_user_id: int | None = None) -> None:
    get_app_module().projects.restore_project.execute(project_id, slug, owner_user_id)


def is_supabase_project(project: dict) -> bool:
    return project_rules.is_supabase_project(project.get("project_ref"))


def validate_schedule(schedule: str | None) -> str | None:
    return project_rules.validate_schedule(schedule, ApschedulerCronValidator().check)


# --- Auditoría e historial ---------------------------------------------------

def log_action(accion: str, resultado: str, **kwargs) -> None:
    get_app_module().audit.log_action.execute(accion, resultado, **kwargs)


def list_audit(limit: int = 100, offset: int = 0, owner_user_id: int | None = None) -> list[dict]:
    entries = PostgresAuditRepository().list(limit, offset, owner_user_id)
    return [audit_presenters.audit_entry(e) for e in entries]


def purge_audit(days: int) -> int:
    return get_app_module().audit.purge_audit.execute(days)


def record_backup(
    project_id: int,
    resultado: str,
    tamaño_archivo: float | None = None,
    ruta_archivo: str | None = None,
    detalle: str | None = None,
) -> int:
    """Añade una fila al historial de backups (como al terminar un backup)."""
    return PostgresBackupHistoryRepository().record(
        project_id, resultado, tamaño_archivo, ruta_archivo, detalle
    )


def purge_history(days: int) -> int:
    return PostgresBackupHistoryRepository().purge_older_than(days)
