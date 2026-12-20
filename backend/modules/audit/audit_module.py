"""AuditModule: registra acciones en el log de auditoría y las lista.

imports:     SharedModule
providers:   PostgresAuditRepository
exports:     log_action (lo usan los demás módulos), list_audit,
             purge_audit (purga de retención del módulo backups)
controller:  presentation/controller.py (/api/audit)
"""

from __future__ import annotations

from modules.audit.application.ports import AuditRepository
from modules.audit.application.use_cases.list_audit import ListAudit
from modules.audit.application.use_cases.log_action import LogAction
from modules.audit.application.use_cases.purge_audit import PurgeAudit
from modules.audit.infrastructure.audit_repository import PostgresAuditRepository
from modules.audit.presentation import controller
from shared.shared_module import SharedModule


class AuditModule:
    def __init__(self, shared: SharedModule) -> None:
        # --- providers ---
        repository: AuditRepository = PostgresAuditRepository()

        # --- exports ---
        self.log_action = LogAction(repository)
        self.list_audit = ListAudit(repository)
        self.purge_audit = PurgeAudit(repository)

        # --- controller ---
        self.router = controller.router
