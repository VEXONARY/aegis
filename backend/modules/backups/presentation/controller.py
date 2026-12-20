"""Controller del módulo backups: API de copias (/api/backups)."""

from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from modules.backups.presentation import presenters
from shared.presentation.dependencies import app_module, get_current_user, require_admin

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/backups", tags=["backups"])


@router.get("/jobs/{job_id}")
async def get_backup_job(
    job_id: str, user: dict = Depends(get_current_user), m: AppModule = Depends(app_module)
):
    return presenters.job(m.backups.get_job.execute(user, job_id))


@router.get("/{backup_id}/download")
async def download_backup(
    backup_id: int,
    file_format: str = Query("dump", alias="format", pattern="^(dump|sql)$"),
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    download = m.backups.download_backup.execute(admin, backup_id, file_format)
    return StreamingResponse(
        download.chunks,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(download.filename)}"},
    )


@router.get("")
async def list_backups(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict = Depends(get_current_user),
    m: AppModule = Depends(app_module),
):
    result = m.backups.list_backups.execute(user, page, page_size)
    total_count = result.total
    return {
        "rows": [presenters.listed_backup(r) for r in result.records],
        "total": total_count,
        "page": page,
        "page_size": page_size,
        "pages": (total_count + page_size - 1) // page_size if total_count else 0,
    }
