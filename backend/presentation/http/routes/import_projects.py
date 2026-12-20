"""API de importación de proyectos Supabase para la app móvil."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Request

from shared.presentation.dependencies import Container, container, require_admin

router = APIRouter(prefix="/api/import", tags=["import_projects"])


@router.post("/fetch")
async def fetch_projects(
    request: Request, admin: dict = Depends(require_admin), c: Container = Depends(container)
):
    data = await request.json()
    pat = (data.get("pat") or "").strip()
    available, existing_count = await asyncio.to_thread(
        c.fetch_importable.execute, admin["id"], pat
    )
    return {
        "available": available,
        "existing_count": existing_count,
    }


@router.post("/create")
async def create_imported_projects(
    request: Request, admin: dict = Depends(require_admin), c: Container = Depends(container)
):
    data = await request.json()
    result = await asyncio.to_thread(
        c.import_projects.execute,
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
