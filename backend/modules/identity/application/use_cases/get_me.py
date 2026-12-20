"""Caso de uso: datos de la cuenta del usuario actual."""

from __future__ import annotations

from modules.identity.application.ports import UserRepository
from modules.identity.domain.entities import AppUser


class GetMe:
    def __init__(self, users: UserRepository):
        self._users = users

    def execute(self, user_id: int) -> AppUser | None:
        return self._users.get_by_id(user_id)
