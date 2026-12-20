"""Controller del módulo accounts: API de cuentas o grupos de conexión (Supabase o PostgreSQL directo)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends, Request

from modules.accounts.presentation import presenters
from shared.presentation.dependencies import app_module, require_admin

if TYPE_CHECKING:
    from shared.presentation.dependencies import AppModule

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("")
async def list_accounts(admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)):
    """Listado de cuentas Supabase (posible información sensible): solo admin."""
    return [presenters.account(a) for a in m.accounts.list_accounts.execute(owner_user_id=admin["id"])]


@router.post("")
async def create_account(
    request: Request, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    data = await request.json()
    account_id = m.accounts.create_account.execute(
        data.get("nombre", ""),
        data.get("pat", ""),
        provider=data.get("provider", "supabase"),
        owner_user_id=admin["id"],
    )
    return {"id": account_id}


@router.get("/{account_id}")
async def get_account(
    account_id: int, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    return presenters.account(m.accounts.get_account.execute(account_id, owner_user_id=admin["id"]))


@router.put("/{account_id}")
async def update_account(
    account_id: int,
    request: Request,
    admin: dict = Depends(require_admin),
    m: AppModule = Depends(app_module),
):
    data = await request.json()
    m.accounts.update_account.execute(
        account_id,
        nombre=data.get("nombre") or None,
        pat=data.get("pat") or None,
        provider=data.get("provider") or None,
        owner_user_id=admin["id"],
    )
    return {"ok": True}


@router.delete("/{account_id}")
async def delete_account(
    account_id: int, admin: dict = Depends(require_admin), m: AppModule = Depends(app_module)
):
    m.accounts.delete_account.execute(account_id, owner_user_id=admin["id"])
    return {"ok": True}
