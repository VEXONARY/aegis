"""Puerto de persistencia de la auditoría."""

from __future__ import annotations

from typing import Protocol

from modules.audit.domain.entities import AuditEntry


class AuditRepository(Protocol):
    def add(
        self,
        accion: str,
        resultado: str,
        app_user_id: int | None,
        project_id: int | None,
        detalle: str | None,
    ) -> None: ...

    def list(self, limit: int, offset: int, owner_user_id: int | None) -> list[AuditEntry]:
        """Más reciente primero. Con `owner_user_id`, solo lo que ve ese usuario."""
        ...

    def count(self, owner_user_id: int | None) -> int: ...

    def purge_older_than(self, days: int) -> int:
        """Borra entradas de más de `days` días y devuelve cuántas borró."""
        ...
