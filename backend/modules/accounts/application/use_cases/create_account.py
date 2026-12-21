"""Caso de uso: crear una cuenta (o reutilizar la que ya existe)."""

from __future__ import annotations

from modules.accounts.application.ports import AccountRepository
from modules.accounts.domain.rules import PAT_REQUIRED, validate_provider
from modules.audit.application.use_cases.log_action import LogAction
from shared.application.ports import SecretCipher
from shared.domain.errors import InvalidInput


class CreateAccount:
    def __init__(self, repo: AccountRepository, cipher: SecretCipher, log_action: LogAction):
        self._repo = repo
        self._cipher = cipher
        self._log_action = log_action

    def execute(
        self,
        nombre: str,
        pat: str,
        provider: str = "supabase",
        owner_user_id: int | None = None,
        *,
        audit: bool = True,
    ) -> int:
        raw_provider = provider
        provider = validate_provider(provider)
        nombre = nombre.strip()
        pat = (pat or "").strip()
        if not nombre:
            raise InvalidInput("El nombre de la cuenta es obligatorio.")
        if provider == "supabase" and not pat:
            raise InvalidInput(PAT_REQUIRED)

        account_id = self._find_existing(nombre, pat, provider, owner_user_id)
        if account_id is None:
            account_id = self._repo.add(nombre, provider, self._cipher.seal(pat), owner_user_id)
        if audit:
            self._log_action.execute(
                "app_cuenta_crear", "ok", app_user_id=owner_user_id,
                detalle=f"cuenta '{nombre}' ({raw_provider})",
            )
        return account_id

    def _find_existing(
        self, nombre: str, pat: str, provider: str, owner_user_id: int | None
    ) -> int | None:
        if provider != "supabase":
            # Los grupos genéricos se deduplican por nombre y proveedor.
            return self._repo.find_group(provider, nombre, owner_user_id)
        # Reutiliza la cuenta activa que ya tenga este mismo PAT para no
        # duplicar registros al reimportar (p. ej. tras eliminar un proyecto).
        for row in self._repo.list_active(owner_user_id):
            plain = self._cipher.unseal(row.pat_sealed) if row.pat_sealed else ""
            if plain == pat:
                if row.nombre != nombre or row.provider != provider:
                    self._repo.rename(row.id, nombre, provider)
                return row.id
        return None
