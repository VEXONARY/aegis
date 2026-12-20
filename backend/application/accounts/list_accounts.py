"""Caso de uso: listar las cuentas del propietario."""

from __future__ import annotations

from application.accounts.account_view import to_account
from application.ports.accounts import AccountRepository
from shared.application.ports import PatCipher
from domain.accounts.entities import Account


class ListAccounts:
    def __init__(self, repo: AccountRepository, cipher: PatCipher):
        self._repo = repo
        self._cipher = cipher

    def execute(self, owner_user_id: int | None = None) -> list[Account]:
        return [to_account(r, self._cipher) for r in self._repo.list(owner_user_id)]
