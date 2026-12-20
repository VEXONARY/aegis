"""Entradas de auditoría → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from modules.audit.domain.entities import AuditEntry


def audit_entry(e: AuditEntry) -> dict:
    """Columnas de `audit_log`, `app_user`, `project_slug`, `fecha` y `origen`."""
    return {
        "id": e.id,
        "app_user_id": e.app_user_id,
        "project_id": e.project_id,
        "accion": e.accion,
        "resultado": e.resultado,
        "detalle": e.detalle,
        "timestamp": e.timestamp,
        "app_user": e.app_user,
        "project_slug": e.project_slug,
        "fecha": e.timestamp,
        "origen": f"App · {e.app_user}" if e.app_user else "Sistema",
    }
