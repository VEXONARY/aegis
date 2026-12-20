"""Entidades del contexto de auditoría."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """Una fila de `audit_log` con el usuario y el proyecto ya resueltos."""

    id: int
    timestamp: str
    app_user_id: int | None
    project_id: int | None
    accion: str
    resultado: str
    detalle: str | None
    app_user: str | None
    project_slug: str | None
