"""Caso de uso: listar la auditoría visible para un usuario."""

from __future__ import annotations

from modules.audit.application.ports import AuditRepository
from modules.audit.domain.entities import AuditEntry


class ListAudit:
    def __init__(self, repo: AuditRepository):
        self._repo = repo

    def execute(self, user: dict, limit: int, offset: int) -> tuple[list[AuditEntry], int]:
        """Devuelve la página pedida y el total. Todo rol (admin incluido)
        ve solo sus proyectos y sus acciones sin proyecto."""
        owner_user_id = user["id"]
        entries = self._repo.list(limit, offset, owner_user_id)
        return entries, self._repo.count(owner_user_id)
