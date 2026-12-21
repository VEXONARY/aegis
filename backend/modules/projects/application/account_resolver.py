"""Cuenta (grupo de conexión) compatible con un proyecto."""

from __future__ import annotations

from modules.accounts.application.ports import AccountRepository
from modules.accounts.application.use_cases.ensure_default_group import EnsureDefaultGroup
from shared.domain.errors import InvalidInput


class AccountResolver:
    def __init__(self, accounts: AccountRepository, ensure_default_group: EnsureDefaultGroup):
        self._accounts = accounts
        self._ensure_default_group = ensure_default_group

    def resolve(self, account_id: int | None, provider: str, owner_user_id: int | None = None) -> int:
        if account_id:
            account = self._accounts.get(account_id)
            if account is None:
                raise InvalidInput("La cuenta asociada no existe.")
            if owner_user_id is not None and account.owner_user_id != owner_user_id:
                raise InvalidInput("La cuenta asociada no pertenece a tu usuario.")
            if account.provider != provider:
                raise InvalidInput(
                    f"La cuenta seleccionada es de tipo '{account.provider}' y el proyecto "
                    f"es de tipo '{provider}'. Elige una cuenta compatible."
                )
            return account_id

        # Sin cuenta explícita: solo los proyectos genéricos usan el grupo por defecto.
        if provider != "postgres":
            raise InvalidInput("La cuenta es obligatoria para proyectos Supabase.")
        return self._ensure_default_group.execute(owner_user_id)
