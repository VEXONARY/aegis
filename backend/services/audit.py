"""Fachada temporal: se elimina en la Task 9.

Mantiene la API vieja de auditoría y delega en AppModule.
"""

from __future__ import annotations

from modules.audit.presentation import presenters
from services._composition import get_app_module


def log_action(
    accion: str,
    resultado: str,
    app_user_id: int | None = None,
    project_id: int | None = None,
    detalle: str | None = None,
) -> None:
    get_app_module().audit.log_action.execute(
        accion, resultado, app_user_id=app_user_id, project_id=project_id, detalle=detalle
    )


def list_audit(
    limit: int = 100, offset: int = 0, owner_user_id: int | None = None
) -> list[dict]:
    entries = get_app_module().audit.repository.list(limit, offset, owner_user_id)
    return [presenters.audit_entry(e) for e in entries]


def count_audit() -> int:
    return get_app_module().audit.repository.count(None)


def count_audit_for_user(owner_user_id: int) -> int:
    return get_app_module().audit.repository.count(owner_user_id)


def purge_old(days: int) -> int:
    """Borra entradas de auditoría anteriores a `days` días. Devuelve nº borrado."""
    return get_app_module().audit.repository.purge_older_than(days)
