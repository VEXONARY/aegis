"""Forma pública de un proyecto (la conexión va enmascarada y sin contraseña).

Vive en application, y no en presentation, porque la usan dos controllers:
el de projects y el historial de backups (`/api/projects/{id}/history`), y
un módulo no puede importar la presentación de otro.
"""

from __future__ import annotations

from modules.projects.domain.entities import Project


def project_view(p: Project) -> dict:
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
        "runner": p.runner,
        "connection_masked": p.connection_masked,
        "connection_info": p.connection_info,
        "ultimo_backup": p.ultimo_backup,
        "tamaño_archivo": p.ultimo_tamano,
    }
