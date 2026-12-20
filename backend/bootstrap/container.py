"""Raíz de composición: construye adaptadores y casos de uso una sola vez."""

from __future__ import annotations

import threading
from functools import cached_property

from modules.audit.application.use_cases.log_action import LogAction
from modules.accounts.accounts_module import AccountsModule
from modules.audit.audit_module import AuditModule
from modules.identity.identity_module import IdentityModule
from shared.shared_module import SharedModule
from application.projects.account_resolver import AccountResolver
from application.projects.connection_status import ConnectionStatus
from application.projects.create_project import CreateProject
from application.projects.delete_project import DeleteProject
from application.projects.fetch_importable import FetchImportable
from application.projects.get_project import GetProject
from application.projects.import_projects import ImportProjects
from application.projects.list_projects import ListProjects
from application.projects.resolve_connection import ResolveConnection
from application.projects.restore_project import RestoreProject
from application.projects.test_connection import TestConnection
from application.projects.update_project import UpdateProject
from shared.application.ports import PatCipher
from application.ports.projects import (
    ConnectionRateLimiter,
    ProjectRepository,
    ProviderGateway,
    ScheduleSync,
    ScheduleValidator,
)
from infrastructure.backup.cron import ApschedulerCronValidator
from infrastructure.backup.schedule_sync import SchedulerJobsSync
from infrastructure.persistence.postgres.projects_repository import PostgresProjectRepository
from infrastructure.providers.connection_limits import InMemoryConnectionLimiter
from infrastructure.providers.gateway import DefaultProviderGateway


class Container:
    def __init__(self) -> None:
        # Los adaptadores con estado en memoria se crean aquí y no de forma
        # perezosa: `cached_property` no tiene cerrojo y dos hilos podrían
        # crear dos instancias (dos fuentes de estado).
        # Módulos ya migrados (transitorio: AppModule los compone al final).
        self.shared = SharedModule()
        self.audit = AuditModule(self.shared)
        self.accounts = AccountsModule(self.shared, self.audit)
        self.identity = IdentityModule(self.shared, self.audit)
        self.log_action: LogAction = self.audit.log_action
        self.pat_cipher: PatCipher = self.shared.pat_cipher

        self.connection_limits: ConnectionRateLimiter = InMemoryConnectionLimiter()

    # --- Proyectos ---
    @cached_property
    def projects(self) -> ProjectRepository:
        return PostgresProjectRepository()

    @cached_property
    def provider_gateway(self) -> ProviderGateway:
        return DefaultProviderGateway()

    @cached_property
    def schedule_validator(self) -> ScheduleValidator:
        return ApschedulerCronValidator()

    @cached_property
    def schedule_sync(self) -> ScheduleSync:
        return SchedulerJobsSync()

    @cached_property
    def project_accounts(self) -> AccountResolver:
        return AccountResolver(self.accounts.repository, self.accounts.ensure_default_group)

    @cached_property
    def resolve_connection(self) -> ResolveConnection:
        return ResolveConnection(self.projects, self.provider_gateway)

    @cached_property
    def list_projects(self) -> ListProjects:
        return ListProjects(self.projects)

    @cached_property
    def get_project(self) -> GetProject:
        return GetProject(self.projects)

    @cached_property
    def create_project(self) -> CreateProject:
        return CreateProject(self.projects, self.project_accounts, self.pat_cipher,
                             self.schedule_validator, self.schedule_sync, self.log_action)

    @cached_property
    def update_project(self) -> UpdateProject:
        return UpdateProject(self.projects, self.project_accounts, self.pat_cipher,
                             self.schedule_validator, self.schedule_sync, self.log_action)

    @cached_property
    def delete_project(self) -> DeleteProject:
        return DeleteProject(self.projects, self.schedule_sync, self.log_action)

    @cached_property
    def restore_project(self) -> RestoreProject:
        return RestoreProject(self.projects, self.schedule_sync, self.log_action)

    @cached_property
    def test_connection(self) -> TestConnection:
        return TestConnection(self.connection_limits, self.resolve_connection,
                              self.provider_gateway)

    @cached_property
    def connection_status(self) -> ConnectionStatus:
        return ConnectionStatus(self.projects, self.get_project, self.provider_gateway)

    @cached_property
    def fetch_importable(self) -> FetchImportable:
        return FetchImportable(self.projects, self.provider_gateway)

    @cached_property
    def import_projects(self) -> ImportProjects:
        return ImportProjects(self.provider_gateway, self.accounts.create_account, self.create_project,
                              self.log_action)

    def routers(self) -> list:
        """Routers en el orden en que se montan hoy (transitorio hasta AppModule)."""
        from presentation.http.routes import backups, import_projects, projects

        return [self.identity.router, self.accounts.router, projects.router, import_projects.router,
                backups.router, self.audit.router]


_container: Container | None = None
_container_lock = threading.Lock()


def get_container() -> Container:
    """Instancia única, creada al primer uso (también con peticiones concurrentes)."""
    global _container
    if _container is None:
        with _container_lock:
            if _container is None:
                _container = Container()
    return _container


def reset_container() -> None:
    """Descarta la instancia (las pruebas parten de estado limpio)."""
    global _container
    with _container_lock:
        _container = None
