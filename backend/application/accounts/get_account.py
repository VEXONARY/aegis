"""Caso de uso: leer una cuenta del propietario."""

from __future__ import annotations

from application.accounts.account_view import to_account
from application.ports.accounts import AccountRepository
from shared.application.ports import PatCipher
from domain.accounts.entities import Account
from shared.domain.errors import NotFound


class GetAccount:
    def __init__(self, repo: AccountRepository, cipher: PatCipher):
        self._repo = repo
        self._cipher = cipher

    def execute(self, account_id: int, owner_user_id: int | None = None) -> Account:
        record = self._repo.get(account_id, owner_user_id)
        if record is None:
            raise NotFound("Cuenta no encontrada.")
        return to_account(record, self._cipher)
