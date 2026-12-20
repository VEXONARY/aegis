"""Fachada temporal: se elimina en la Task 9.

Mantiene la API vieja de proyectos (la usan `backup/*` y las pruebas) y
delega en AppModule. Las funciones no escriben auditoría ni reprograman
los backups (antes lo hacía la ruta).
"""

from __future__ import annotations

from modules.projects.domain import rules
from modules.projects.domain.rules import MAX_SLUG_LENGTH, PROVIDERS, slugify  # noqa: F401  (compatibilidad)
from modules.projects.presentation import presenters
from services._composition import get_app_module
from shared.domain.errors import InvalidInput, NotFound
from shared.infrastructure import database as db

ProjectError = InvalidInput


def _validate_schedule(schedule: str | None) -> str | None:
    return rules.validate_schedule(schedule, get_app_module().projects.schedule_validator.check)


def is_supabase_project(project: dict) -> bool:
    """True si el proyecto tiene ref de Supabase (usa Management API)."""
    return rules.is_supabase_project(project.get("project_ref"))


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
        backup_options, owner_user_id, audit=False, sync=False,
    )


def get_project(
    project_id: int, include_secret: bool = False, owner_user_id: int | None = None
) -> dict | None:
    repository = get_app_module().projects.repository
    project = repository.get(project_id, owner_user_id)
    if project is None:
        return None
    data = presenters.project(project)
    if include_secret:
        plain = repository.get_connection(project_id, owner_user_id)
        data["connection_masked"] = plain
        data["connection_plain"] = plain
    return data


def get_by_slug(slug: str) -> dict | None:
    project = get_app_module().projects.repository.get_by_slug(slug)
    return presenters.project(project) if project is not None else None


def list_projects(
    only_active: bool = True,
    provider: str | None = None,
    owner_user_id: int | None = None,
) -> list[dict]:
    if provider:
        provider = rules.validate_provider(provider)
    return [
        presenters.project(p)
        for p in get_app_module().projects.repository.list(only_active, provider, owner_user_id)
    ]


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
        provider, backup_options, owner_user_id, audit=False, sync=False,
    )


def delete_project(project_id: int, owner_user_id: int | None = None) -> None:
    """Eliminación lógica: desactiva el proyecto y libera el slug."""
    try:
        get_app_module().projects.delete_project.execute(
            project_id, owner_user_id, audit=False, sync=False
        )
    except NotFound:
        raise ProjectError("El proyecto no existe.") from None


def restore_project(
    project_id: int, slug: str | None = None, owner_user_id: int | None = None
) -> None:
    get_app_module().projects.restore_project.execute(
        project_id, slug, owner_user_id, audit=False, sync=False
    )


def last_backup_ok(project_id: int) -> str | None:
    row = db.fetch_one(
        "SELECT fecha FROM backup_history WHERE project_id = ? AND resultado = 'ok' ORDER BY fecha DESC LIMIT 1",
        (project_id,),
    )
    return row["fecha"] if row else None


def project_extra_status(project_id: int) -> dict:
    """Datos de estado no sensibles para los clientes de la API."""
    history = db.fetch_all(
        "SELECT resultado, COUNT(*) AS c FROM backup_history WHERE project_id = ? GROUP BY resultado",
        (project_id,),
    )
    stats = {"backups_ok": 0, "backups_error": 0}
    for row in history:
        stats[f"backups_{row['resultado']}"] = row["c"]
    return stats
