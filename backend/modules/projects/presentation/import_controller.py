"""Controller de importación del módulo projects: trae proyectos de Supabase."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Request

from shared.presentation.dependencies import app_module, require_admin

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/import", tags=["import_projects"])


@router.post("/fetch")
async def fetch_projects(
    request: Request, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    data = await request.json()
    pat = (data.get("pat") or "").strip()
    available, existing_count = await asyncio.to_thread(
        m.projects.fetch_importable.execute, admin["id"], pat
    )
    return {
        "available": available,
        "existing_count": existing_count,
    }


@router.post("/create")
async def create_imported_projects(
    request: Request, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    data = await request.json()
    result = await asyncio.to_thread(
        m.projects.import_projects.execute,
        admin["id"],
        pat=(data.get("pat") or "").strip(),
        selected=data.get("selected_projects") or [],
        account_name=(data.get("account_name") or "").strip(),
        db_password=(data.get("db_password") or "").strip() or None,
        pooler_mode=(data.get("pooler_mode") or "session").strip().lower(),
        test_connection=bool(data.get("test_connection")),
    )
    return {
        "created": result.created,
        "errors": result.errors,
        "account_name": result.account_name,
    }
