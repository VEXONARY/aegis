"""Controller del módulo projects: API de proyectos."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from modules.projects.presentation import presenters
from services import audit as audit_srv
from services import backup_history as history_srv
from services import backup_jobs as jobs_srv
from services import projects as projects_srv
from shared.infrastructure.config import settings
from shared.presentation.dependencies import app_module, get_current_user, require_admin
from shared.presentation.parse import as_bool

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("/{project_id}/backup-jobs", status_code=202)
async def enqueue_backup(project_id: int, request: Request, admin: dict = Depends(require_admin)):
    project = projects_srv.get_project(project_id, owner_user_id=admin["id"])
    if project is None or not project["activo"]:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 200:
        raise HTTPException(status_code=400, detail="Envía una cabecera Idempotency-Key válida.")
    try:
        job = jobs_srv.create(project_id, admin["id"], key)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit_srv.log_action("app_backup_solicitado", "ok", app_user_id=admin["id"],
                         project_id=project_id, detalle=f"job={job['id']}")
    return job


@router.get("")
async def list_projects(
    estado: str = Query("activos"),
    provider: str | None = Query(None),
    user: dict = Depends(get_current_user),
    m: AppModule = Depends(app_module),
):
    return [presenters.project(p) for p in m.projects.list_projects.execute(user, estado, provider)]


@router.get("/active")
async def active_projects(user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)):
    """Proyectos activos, útil para selects y permisos."""
    return [presenters.project(p) for p in m.projects.list_projects.execute(user)]


@router.post("/test-connection")
async def test_connection(
    request: Request, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    """Prueba una conexión PostgreSQL antes de guardarla."""
    data = await request.json()
    result = await asyncio.to_thread(m.projects.test_connection.execute, admin, data)
    return presenters.connection_test(result)


def _account_id(data: dict) -> int | None:
    try:
        return int(data.get("account_id") or 0) or None
    except (TypeError, ValueError):
        return None


@router.post("")
async def create_project(
    request: Request, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    data = await request.json()
    account_id = _account_id(data)
    connection = m.projects.resolve_connection.execute(data, owner_user_id=admin["id"])
    project_id = m.projects.create_project.execute(
        slug=data.get("slug", ""),
        nombre=data.get("nombre", ""),
        account_id=account_id,
        connection=connection,
        project_ref=data.get("project_ref", ""),
        schedule=data.get("schedule") or None,
        provider=data.get("provider") or None,
        backup_options=data.get("backup_options"),
        owner_user_id=admin["id"],
    )
    return {"id": project_id}


@router.get("/{project_id}")
async def get_project(
    project_id: int, user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)
):
    return presenters.project(m.projects.get_project.execute(user, project_id))


@router.get("/{project_id}/connection")
async def project_connection(
    project_id: int, user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)
):
    """Comprueba si Aegis puede conectarse ahora mismo a una base guardada."""
    result = await asyncio.to_thread(m.projects.connection_status.execute, user, project_id)
    return {
        "estado": result.estado,
        "detalle": result.detalle,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }


@router.put("/{project_id}")
async def update_project(
    project_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    data = await request.json()
    account_id = _account_id(data)
    connection = m.projects.resolve_connection.execute(
        data, owner_user_id=admin["id"], project_id=project_id, allow_empty=True
    )
    m.projects.update_project.execute(
        project_id,
        slug=data.get("slug") or None,
        nombre=data.get("nombre") or None,
        account_id=account_id,
        connection=connection,
        # "" explícito = convertir a PostgreSQL genérica; clave ausente = sin cambio.
        project_ref=data.get("project_ref") if "project_ref" in data else None,
        activo=as_bool(data.get("activo"), None) if "activo" in data else None,
        schedule=data.get("schedule"),
        provider=data.get("provider") or None,
        backup_options=data.get("backup_options") if "backup_options" in data else None,
        owner_user_id=admin["id"],
    )
    return {"ok": True}


@router.delete("/{project_id}")
async def delete_project(
    project_id: int, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    m.projects.delete_project.execute(project_id, owner_user_id=admin["id"])
    return {"ok": True}


@router.post("/{project_id}/restore")
async def restore_project(
    project_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    data = {}
    try:
        data = await request.json()
    except Exception:
        pass
    m.projects.restore_project.execute(project_id, slug=data.get("slug") or None, owner_user_id=admin["id"])
    return {"ok": True}


@router.get("/{project_id}/history")
async def project_history(
    project_id: int, user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)
):
    project = presenters.project(m.projects.get_project.execute(user, project_id))
    stats = projects_srv.project_extra_status(project_id)
    rows = history_srv.recent(project_id, limit=25)
    backup_root = Path(settings().backup_dir)
    for row in rows:
        if row["ruta_archivo"]:
            path = Path(row["ruta_archivo"])
            try:
                row["ruta_archivo"] = path.resolve().relative_to(backup_root.resolve()).as_posix()
            except (OSError, ValueError):
                row["ruta_archivo"] = path.name
    return {
        "project": project,
        "rows": rows,
        "stats": stats,
    }
