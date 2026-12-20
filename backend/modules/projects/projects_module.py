"""ProjectsModule: proyectos (bases de datos a respaldar), sus conexiones
y la importación desde Supabase.

imports:     SharedModule (pat_cipher), AuditModule (log_action),
             AccountsModule (repository, ensure_default_group, create_account)
providers:   PostgresProjectRepository, DefaultProviderGateway (postgres y
             supabase), validador de cron, AccountResolver y el
             límite en memoria de pruebas de conexión
exports:     los casos de uso de /api/projects y /api/import;
             get_backup_target y list_active_projects (para el módulo backups);
             schedule_sync (relé que app_module.py conecta con el scheduler
             de backups); repository y schedule_validator (solo para las
             fachadas heredadas de services/)
controller:  presentation/controller.py (/api/projects) y
             presentation/import_controller.py (/api/import)
"""

from __future__ import annotations

from modules.accounts.accounts_module import AccountsModule
from modules.audit.audit_module import AuditModule
from modules.projects.application.account_resolver import AccountResolver
from modules.projects.application.ports import (
    ConnectionRateLimiter,
    ProjectRepository,
    ProviderGateway,
    ScheduleSync,
    ScheduleValidator,
)
from modules.projects.application.schedule_relay import ScheduleSyncRelay
from modules.projects.application.use_cases.connection_status import ConnectionStatus
from modules.projects.application.use_cases.create_project import CreateProject
from modules.projects.application.use_cases.delete_project import DeleteProject
from modules.projects.application.use_cases.fetch_importable import FetchImportable
from modules.projects.application.use_cases.get_backup_target import GetBackupTarget
from modules.projects.application.use_cases.get_project import GetProject
from modules.projects.application.use_cases.import_projects import ImportProjects
from modules.projects.application.use_cases.list_active_projects import ListActiveProjects
from modules.projects.application.use_cases.list_projects import ListProjects
from modules.projects.application.use_cases.resolve_connection import ResolveConnection
from modules.projects.application.use_cases.restore_project import RestoreProject
from modules.projects.application.use_cases.test_connection import TestConnection
from modules.projects.application.use_cases.update_project import UpdateProject
from modules.projects.infrastructure.cron import ApschedulerCronValidator
from modules.projects.infrastructure.projects_repository import PostgresProjectRepository
from modules.projects.infrastructure.providers.connection_limits import InMemoryConnectionLimiter
from modules.projects.infrastructure.providers.gateway import DefaultProviderGateway
from modules.projects.presentation import controller, import_controller
from shared.shared_module import SharedModule


class ProjectsModule:
    def __init__(self, shared: SharedModule, audit: AuditModule,
                 accounts: AccountsModule) -> None:
        log_action = audit.log_action
        cipher = shared.pat_cipher

        # --- providers ---
        self.repository: ProjectRepository = PostgresProjectRepository()
        self.schedule_validator: ScheduleValidator = ApschedulerCronValidator()
        gateway: ProviderGateway = DefaultProviderGateway()
        connection_limits: ConnectionRateLimiter = InMemoryConnectionLimiter()
        # app_module.py conecta el relé con el scheduler de BackupsModule.
        self.schedule_sync = ScheduleSyncRelay()
        schedule_sync: ScheduleSync = self.schedule_sync
        project_accounts = AccountResolver(accounts.repository, accounts.ensure_default_group)

        # --- exports ---
        self.list_projects = ListProjects(self.repository)
        self.get_project = GetProject(self.repository)
        # Para el módulo backups (scheduler y worker, sin propietario).
        self.get_backup_target = GetBackupTarget(self.repository)
        self.list_active_projects = ListActiveProjects(self.repository)
        self.create_project = CreateProject(self.repository, project_accounts, cipher,
                                            self.schedule_validator, schedule_sync, log_action)
        self.update_project = UpdateProject(self.repository, project_accounts, cipher,
                                            self.schedule_validator, schedule_sync, log_action)
        self.delete_project = DeleteProject(self.repository, schedule_sync, log_action)
        self.restore_project = RestoreProject(self.repository, schedule_sync, log_action)
        self.resolve_connection = ResolveConnection(self.repository, gateway)
        self.test_connection = TestConnection(connection_limits, self.resolve_connection, gateway)
        self.connection_status = ConnectionStatus(self.repository, self.get_project, gateway)
        self.fetch_importable = FetchImportable(self.repository, gateway)
        self.import_projects = ImportProjects(gateway, accounts.create_account,
                                              self.create_project, log_action)

        self.router = controller.router
        self.import_router = import_controller.router
