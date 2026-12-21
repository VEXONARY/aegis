"""Caso de uso: datos de la cuenta del usuario actual."""

from __future__ import annotations

from application.ports.identity import UserRepository
from domain.identity.entities import AppUser


class GetMe:
    def __init__(self, users: UserRepository):
        self._users = users

    def execute(self, user_id: int) -> AppUser | None:
        return self._users.get_by_id(user_id)
