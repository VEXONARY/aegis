"""Caso de uso: editar nombre, PAT o proveedor de una cuenta."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.accounts.application.ports import AccountRepository
from shared.application.ports import PatCipher
from modules.accounts.domain.rules import PAT_REQUIRED, validate_provider
from shared.domain.errors import InvalidInput


class UpdateAccount:
    def __init__(self, repo: AccountRepository, cipher: PatCipher, log_action: LogAction):
        self._repo = repo
        self._cipher = cipher
        self._log_action = log_action

    def execute(
        self,
        account_id: int,
        nombre: str | None = None,
        pat: str | None = None,
        provider: str | None = None,
        owner_user_id: int | None = None,
        *,
        audit: bool = True,
    ) -> None:
        current = self._repo.get(account_id, owner_user_id)
        if current is None:
            raise InvalidInput("La cuenta no existe.")

        new_provider = validate_provider(provider if provider is not None else current.provider)
        new_nombre = (nombre or "").strip() or current.nombre
        new_sealed = (
            self._cipher.seal(pat.strip())
            if pat is not None and pat.strip()
            else current.pat_sealed
        )
        plain_pat = self._cipher.unseal(new_sealed) if new_sealed else ""
        if new_provider == "supabase" and not plain_pat:
            raise InvalidInput(PAT_REQUIRED)

        self._repo.update(account_id, new_nombre, new_provider, new_sealed, owner_user_id)
        if audit:
            self._log_action.execute(
                "app_cuenta_editar", "ok", app_user_id=owner_user_id,
                detalle=f"cuenta id {account_id}",
            )
