"""Controller del módulo backups bajo /api/projects/{id}: encolar un backup y
ver el historial de un proyecto (como un controller anidado de NestJS)."""

from __future__ import annotations

import os
import tempfile
from typing import TYPE_CHECKING
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request

from modules.backups.presentation import presenters
from modules.projects.application.project_view import project_view
from shared.presentation.dependencies import app_module, get_current_user, require_admin
from shared.infrastructure.config import settings

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("/{project_id}/device-backups", status_code=201)
async def upload_device_backup(
    project_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    project = m.projects.get_project.execute(admin, project_id)
    if project.runner != "device":
        raise HTTPException(status_code=409, detail="La base no está configurada para copias desde Android.")

    max_bytes = max(1, int(os.getenv("DEVICE_BACKUP_MAX_MB", "2048"))) * 1024 * 1024
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > max_bytes:
        raise HTTPException(status_code=413, detail="La copia supera el límite permitido.")

    incoming_dir = Path(settings().backup_dir) / ".incoming"
    incoming_dir.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="device-", suffix=".dump", dir=incoming_dir)
    total = 0
    try:
        with os.fdopen(fd, "wb") as output:
            async for chunk in request.stream():
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(status_code=413, detail="La copia supera el límite permitido.")
                output.write(chunk)
        if total == 0:
            raise HTTPException(status_code=400, detail="El archivo de copia está vacío.")
        history_id = m.backups.receive_device_backup.execute(
            admin,
            project_id,
            Path(temp_name),
            request.headers.get("x-pg-dump-version", "desconocida"),
            request.headers.get("idempotency-key"),
        )
        return {"history_id": history_id, "bytes": total}
    finally:
        Path(temp_name).unlink(missing_ok=True)


@router.post("/{project_id}/backup-jobs", status_code=202)
async def enqueue_backup(
    project_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    job = m.backups.enqueue_backup.execute(admin, project_id, request.headers.get("Idempotency-Key"))
    return presenters.job(job, with_slug=False)


@router.get("/{project_id}/history")
async def project_history(
    project_id: int, user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)
):
    result = m.backups.project_history.execute(user, project_id)
    return {
        "project": project_view(result.project),
        "rows": [presenters.history_row(r) for r in result.records],
        "stats": result.stats,
    }
