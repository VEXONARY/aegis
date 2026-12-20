"""API de proyectos."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from presentation.http.dependencies import get_current_user, require_admin
from presentation.http.parse import as_bool
from backup import scheduler_jobs
from services import audit as audit_srv
from services import backup_history as history_srv
from services import backup_jobs as jobs_srv
from infrastructure.providers import connection_limits
from services import projects as projects_srv
from infrastructure.providers import registry as providers
from infrastructure.providers import postgres as postgres_provider
from infrastructure.config import settings

router = APIRouter(prefix="/api/projects", tags=["projects"])

# Segundos máximos para comprobar una base desde la lista (más corto que la prueba manual).
CONNECTION_STATUS_TIMEOUT = 8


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
):
    # Los proyectos desactivados se gestionan solo desde admin.
    if estado in ("eliminados", "todos") and user.get("rol") != "admin":
        raise HTTPException(status_code=403, detail="Solo los administradores pueden ver proyectos desactivados.")
    if estado == "eliminados":
        projects = [p for p in projects_srv.list_projects(
            only_active=False, provider=provider, owner_user_id=user["id"]
        ) if not p["activo"]]
    elif estado == "todos":
        projects = projects_srv.list_projects(
            only_active=False, provider=provider, owner_user_id=user["id"]
        )
    else:
        projects = projects_srv.list_projects(
            only_active=True, provider=provider, owner_user_id=user["id"]
        )
    return projects


@router.get("/active")
async def active_projects(user: dict = Depends(get_current_user)):
    """Proyectos activos, útil para selects y permisos."""
    return projects_srv.list_projects(only_active=True, owner_user_id=user["id"])


def _connection_from_payload(data: dict, *, allow_empty: bool = False) -> str | None:
    """Acepta URI legacy o campos estructurados tipo pgAdmin."""
    connection = (data.get("connection") or "").strip()
    fields = data.get("connection_fields")
    if connection and fields:
        raise HTTPException(
            status_code=400,
            detail="Envía la conexión como URI o como campos estructurados, no ambos.",
        )
    if connection:
        return connection
    if isinstance(fields, dict):
        host = (fields.get("host") or "").strip()
        dbname = (fields.get("maintenance_db") or fields.get("dbname") or fields.get("database") or "").strip()
        username = (fields.get("username") or fields.get("user") or "").strip()
        password = fields.get("password")
        sslmode = (fields.get("sslmode") or "").strip()
        port = fields.get("port", 5432)
        if allow_empty and not any([host, dbname, username, password, sslmode, str(port).strip() not in ("", "5432")]):
            return None
        if not host or not dbname:
            raise HTTPException(
                status_code=400,
                detail="Host y base de datos de mantenimiento son obligatorios.",
            )
        try:
            return postgres_provider.build_dsn(
                host=host,
                port=port,
                dbname=dbname,
                username=username or None,
                password=password if password not in (None, "") else None,
                sslmode=sslmode or None,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if allow_empty:
        return None
    return ""


@router.post("/test-connection")
async def test_connection(request: Request, admin: dict = Depends(require_admin)):
    """Prueba una conexión PostgreSQL antes de guardarla."""
    if not connection_limits.allow(admin["id"]):
        raise HTTPException(
            status_code=429,
            detail="Probaste muchas conexiones seguidas. Espera un minuto y vuelve a intentarlo.",
        )
    data = await request.json()
    provider_name = data.get("provider") or "postgres"
    fields = data.get("connection_fields")
    if isinstance(fields, dict) and not (fields.get("password") or "").strip():
        project_id = data.get("project_id")
        if project_id:
            try:
                project_id = int(project_id)
            except (TypeError, ValueError):
                project_id = None
        if project_id:
            current = projects_srv.get_project(project_id, include_secret=True, owner_user_id=admin["id"])
            if current and current.get("provider") == "postgres":
                try:
                    existing = postgres_provider.parse_dsn(current.get("connection_plain") or "")
                    if existing.get("password"):
                        data = {**data, "connection_fields": {**fields, "password": existing["password"]}}
                except ValueError:
                    pass
    connection = _connection_from_payload(data)
    if not connection:
        raise HTTPException(status_code=400, detail="Debes indicar una conexión.")
    provider = providers.get_provider(provider_name)
    result = await asyncio.to_thread(provider.test_connection, connection)
    return {
        "ok": result.ok,
        "detalle": result.detalle,
        "host": result.host,
        "database": result.database,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }


@router.post("")
async def create_project(request: Request, admin: dict = Depends(require_admin)):
    data = await request.json()
    try:
        account_id = int(data.get("account_id") or 0) or None
    except (TypeError, ValueError):
        account_id = None
    connection = _connection_from_payload(data)
    if not connection:
        raise HTTPException(status_code=400, detail="Debes indicar una conexión.")
    try:
        project_id = projects_srv.create_project(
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
    except projects_srv.ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    scheduler_jobs.resync()
    audit_srv.log_action("app_proyecto_crear", "ok", app_user_id=admin["id"],
                         project_id=project_id, detalle=f"slug '{data.get('slug', '').strip()}'")
    return {"id": project_id}


@router.get("/{project_id}")
async def get_project(project_id: int, user: dict = Depends(get_current_user)):
    project = projects_srv.get_project(project_id, owner_user_id=user["id"])
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    # Los proyectos desactivados solo los ve un admin (coherente con el listado).
    if not project["activo"] and user.get("rol") != "admin":
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return project


@router.get("/{project_id}/connection")
async def project_connection(project_id: int, user: dict = Depends(get_current_user)):
    """Comprueba si Aegis puede conectarse ahora mismo a una base guardada."""
    project = projects_srv.get_project(project_id, include_secret=True, owner_user_id=user["id"])
    if project is None or (not project["activo"] and user.get("rol") != "admin"):
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    provider = providers.provider_for_project(project)
    result = await asyncio.to_thread(
        provider.test_connection, project.get("connection_plain") or "", CONNECTION_STATUS_TIMEOUT
    )
    if not result.checked:
        estado = "sin_comprobar"
    else:
        estado = "conectada" if result.ok else "desconectada"
    return {
        "estado": estado,
        "detalle": result.detalle,
        "server_version": result.server_version,
        "latency_ms": result.latency_ms,
    }


@router.put("/{project_id}")
async def update_project(project_id: int, request: Request, admin: dict = Depends(require_admin)):
    data = await request.json()
    try:
        account_id = int(data.get("account_id") or 0) or None
    except (TypeError, ValueError):
        account_id = None
    try:
        fields = data.get("connection_fields")
        if isinstance(fields, dict) and not (fields.get("password") or "").strip():
            current = projects_srv.get_project(project_id, include_secret=True, owner_user_id=admin["id"])
            if current and current.get("provider") == "postgres":
                try:
                    existing = postgres_provider.parse_dsn(current.get("connection_plain") or "")
                    if existing.get("password"):
                        fields = {**fields, "password": existing["password"]}
                        data = {**data, "connection_fields": fields}
                except ValueError:
                    pass
        connection = _connection_from_payload(data, allow_empty=True)
        projects_srv.update_project(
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
    except projects_srv.ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    scheduler_jobs.resync()
    audit_srv.log_action("app_proyecto_editar", "ok", app_user_id=admin["id"],
                         project_id=project_id)
    return {"ok": True}


@router.delete("/{project_id}")
async def delete_project(project_id: int, admin: dict = Depends(require_admin)):
    if projects_srv.get_project(project_id, owner_user_id=admin["id"]) is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    try:
        projects_srv.delete_project(project_id, owner_user_id=admin["id"])
    except projects_srv.ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    scheduler_jobs.resync()
    audit_srv.log_action("app_proyecto_eliminar", "ok", app_user_id=admin["id"],
                         project_id=project_id, detalle="eliminación lógica, historial conservado")
    return {"ok": True}


@router.post("/{project_id}/restore")
async def restore_project(project_id: int, request: Request, admin: dict = Depends(require_admin)):
    data = {}
    try:
        data = await request.json()
    except Exception:
        pass
    try:
        projects_srv.restore_project(
            project_id, slug=data.get("slug") or None, owner_user_id=admin["id"]
        )
    except projects_srv.ProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    scheduler_jobs.resync()
    audit_srv.log_action("app_proyecto_restaurar", "ok", app_user_id=admin["id"],
                         project_id=project_id)
    return {"ok": True}


@router.get("/{project_id}/history")
async def project_history(project_id: int, user: dict = Depends(get_current_user)):
    project = projects_srv.get_project(project_id, owner_user_id=user["id"])
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    if not project["activo"] and user.get("rol") != "admin":
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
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
