"""Controller del módulo audit: API del log de auditoría."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Query

from modules.audit.presentation import presenters
from shared.presentation.dependencies import app_module, get_current_user

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: dict = Depends(get_current_user),
    m: AppModule = Depends(app_module),
):
    offset = (page - 1) * page_size
    entries, total = m.audit.list_audit.execute(user, limit=page_size, offset=offset)
    return {
        "rows": [presenters.audit_entry(e) for e in entries],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
    }
