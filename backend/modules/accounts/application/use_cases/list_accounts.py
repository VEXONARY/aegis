"""Caso de uso: listar las cuentas del propietario."""

from __future__ import annotations

from modules.accounts.application.account_view import to_account
from modules.accounts.application.ports import AccountRepository
from modules.accounts.domain.entities import Account
from shared.application.ports import SecretCipher


class ListAccounts:
    def __init__(self, repo: AccountRepository, cipher: SecretCipher):
        self._repo = repo
        self._cipher = cipher

    def execute(self, owner_user_id: int | None = None) -> list[Account]:
        return [to_account(r, self._cipher) for r in self._repo.list(owner_user_id)]
