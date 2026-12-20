"""API de cuentas o grupos de conexión (Supabase o PostgreSQL directo)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from presentation.http import presenters
from shared.presentation.dependencies import Container, container, require_admin

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("")
async def list_accounts(admin: dict = Depends(require_admin), c: Container = Depends(container)):
    """Listado de cuentas Supabase (posible información sensible): solo admin."""
    return [presenters.account(a) for a in c.list_accounts.execute(owner_user_id=admin["id"])]


@router.post("")
async def create_account(
    request: Request, admin: dict = Depends(require_admin), c: Container = Depends(container)
):
    data = await request.json()
    account_id = c.create_account.execute(
        data.get("nombre", ""),
        data.get("pat", ""),
        provider=data.get("provider", "supabase"),
        owner_user_id=admin["id"],
    )
    return {"id": account_id}


@router.get("/{account_id}")
async def get_account(
    account_id: int, admin: dict = Depends(require_admin), c: Container = Depends(container)
):
    return presenters.account(c.get_account.execute(account_id, owner_user_id=admin["id"]))


@router.put("/{account_id}")
async def update_account(
    account_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    c: Container = Depends(container),
):
    data = await request.json()
    c.update_account.execute(
        account_id,
        nombre=data.get("nombre") or None,
        pat=data.get("pat") or None,
        provider=data.get("provider") or None,
        owner_user_id=admin["id"],
    )
    return {"ok": True}


@router.delete("/{account_id}")
async def delete_account(
    account_id: int, admin: dict = Depends(require_admin), c: Container = Depends(container)
):
    c.delete_account.execute(account_id, owner_user_id=admin["id"])
    return {"ok": True}
