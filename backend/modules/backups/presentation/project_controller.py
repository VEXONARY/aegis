"""Controller del módulo backups bajo /api/projects/{id}: encolar un backup y
ver el historial de un proyecto (como un controller anidado de NestJS)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Request

from modules.backups.presentation import presenters
from modules.projects.application.project_view import project_view
from shared.presentation.dependencies import app_module, get_current_user, require_admin

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/projects", tags=["projects"])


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
