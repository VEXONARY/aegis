"""Proyectos → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from modules.projects.application.project_view import project_view
from modules.projects.domain.entities import ConnectionTest, Project


def project(p: Project) -> dict:
    """Proyecto para la API: la conexión va enmascarada y sin contraseña."""
    return project_view(p)


def connection_test(result: ConnectionTest) -> dict:
    return {
        "ok": result.ok,
        "detalle": result.detalle,
        "host": result.host,
        "database": result.database,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }
