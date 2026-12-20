"""Raíz de composición: construye adaptadores y casos de uso una sola vez."""

from __future__ import annotations

from functools import cached_property

from application.audit.list_audit import ListAudit
from application.audit.log_action import LogAction
from application.ports.audit import AuditRepository
from infrastructure.persistence.postgres.audit_repository import PostgresAuditRepository


class Container:
    # --- Auditoría ---
    @cached_property
    def audit_repository(self) -> AuditRepository:
        return PostgresAuditRepository()

    @cached_property
    def log_action(self) -> LogAction:
        return LogAction(self.audit_repository)

    @cached_property
    def list_audit(self) -> ListAudit:
        return ListAudit(self.audit_repository)


_container: Container | None = None


def get_container() -> Container:
    """Instancia única, creada al primer uso."""
    global _container
    if _container is None:
        _container = Container()
    return _container


def reset_container() -> None:
    """Descarta la instancia (las pruebas parten de estado limpio)."""
    global _container
    _container = None
