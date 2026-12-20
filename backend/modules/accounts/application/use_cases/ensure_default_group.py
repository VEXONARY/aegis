"""Caso de uso: grupo PostgreSQL directo del usuario, creado si falta."""

from __future__ import annotations

from modules.accounts.application.use_cases.create_account import CreateAccount
from modules.accounts.application.ports import AccountRepository
from modules.accounts.domain.rules import DEFAULT_GROUP_NAME


class EnsureDefaultGroup:
    def __init__(self, repo: AccountRepository, create_account: CreateAccount):
        self._repo = repo
        self._create_account = create_account

    def execute(self, owner_user_id: int | None = None) -> int:
        existing = self._repo.find_default_group(owner_user_id)
        if existing is not None:
            return existing
        return self._create_account.execute(
            DEFAULT_GROUP_NAME, "", provider="postgres", owner_user_id=owner_user_id,
            audit=False,
        )
