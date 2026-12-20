"""Fachada temporal: se elimina en la Task 9.

Mantiene la API vieja de cuentas y delega en AppModule. Las funciones no
escriben auditoría (antes la escribía la ruta).
"""

from __future__ import annotations

from modules.accounts.domain.rules import PROVIDERS  # noqa: F401  (compatibilidad)
from modules.accounts.presentation import presenters
from services._composition import get_app_module
from shared.domain.errors import InvalidInput, NotFound

AccountError = InvalidInput


def create_account(
    nombre: str, pat: str, provider: str = "supabase", owner_user_id: int | None = None
) -> int:
    return get_app_module().accounts.create_account.execute(
        nombre, pat, provider, owner_user_id, audit=False
    )


def get_account(account_id: int, owner_user_id: int | None = None) -> dict | None:
    try:
        account = get_app_module().accounts.get_account.execute(account_id, owner_user_id)
    except NotFound:
        return None
    return presenters.account(account)


def list_accounts(owner_user_id: int | None = None) -> list[dict]:
    accounts = get_app_module().accounts.list_accounts.execute(owner_user_id)
    return [presenters.account(a) for a in accounts]


def update_account(
    account_id: int,
    nombre: str | None = None,
    pat: str | None = None,
    provider: str | None = None,
    owner_user_id: int | None = None,
) -> None:
    get_app_module().accounts.update_account.execute(
        account_id, nombre, pat, provider, owner_user_id, audit=False
    )


def delete_account(account_id: int, owner_user_id: int | None = None) -> None:
    try:
        get_app_module().accounts.delete_account.execute(account_id, owner_user_id, audit=False)
    except NotFound:
        pass  # el servicio viejo no distinguía una cuenta inexistente


def get_plaintext_pat(account_id: int) -> str:
    return get_app_module().accounts.reveal_pat.execute(account_id)


def has_pat(account_id: int) -> bool:
    """True si la cuenta tiene un PAT utilizable (solo Supabase)."""
    return bool(get_plaintext_pat(account_id))


def ensure_default_group(owner_user_id: int | None = None) -> int:
    """Devuelve el grupo PostgreSQL directo del usuario, creándolo si falta."""
    return get_app_module().accounts.ensure_default_group.execute(owner_user_id)
