"""Entidades → dicts con la forma exacta que hoy devuelve la API."""

from __future__ import annotations

from domain.projects.entities import ConnectionTest, Project
from shared.infrastructure.config import settings


def project(p: Project) -> dict:
    """Proyecto para la API: la conexión va enmascarada y sin contraseña."""
    return {
        "id": p.id,
        "slug": p.slug,
        "nombre": p.nombre,
        "provider": p.provider,
        "account_id": p.account_id,
        "account_nombre": p.account_nombre,
        "project_ref": p.project_ref,
        "activo": p.activo,
        "created_at": p.created_at,
        "schedule": p.schedule,
        "backup_options": p.backup_options,
        "connection_masked": p.connection_masked,
        "connection_info": p.connection_info,
        "ultimo_backup": p.ultimo_backup,
        "tamaño_archivo": p.ultimo_tamano,
    }


def connection_test(result: ConnectionTest) -> dict:
    return {
        "ok": result.ok,
        "detalle": result.detalle,
        "host": result.host,
        "database": result.database,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }
