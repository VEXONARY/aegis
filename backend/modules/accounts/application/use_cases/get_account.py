"""Caso de uso: leer una cuenta del propietario."""

from __future__ import annotations

from modules.accounts.application.account_view import to_account
from modules.accounts.application.ports import AccountRepository
from modules.accounts.domain.entities import Account
from shared.application.ports import SecretCipher
from shared.domain.errors import NotFound


class GetAccount:
    def __init__(self, repo: AccountRepository, cipher: SecretCipher):
        self._repo = repo
        self._cipher = cipher

    def execute(self, account_id: int, owner_user_id: int | None = None) -> Account:
        record = self._repo.get(account_id, owner_user_id)
        if record is None:
            raise NotFound("Cuenta no encontrada.")
        return to_account(record, self._cipher)
