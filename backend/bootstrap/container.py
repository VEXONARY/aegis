"""Raíz de composición: construye adaptadores y casos de uso una sola vez."""

from __future__ import annotations

import threading
from functools import cached_property

from application.accounts.create_account import CreateAccount
from application.accounts.delete_account import DeleteAccount
from application.accounts.ensure_default_group import EnsureDefaultGroup
from application.accounts.get_account import GetAccount
from application.accounts.list_accounts import ListAccounts
from application.accounts.reveal_pat import RevealPat
from application.accounts.update_account import UpdateAccount
from application.audit.list_audit import ListAudit
from application.audit.log_action import LogAction
from application.identity.authenticate import Authenticate
from application.identity.check_reset_code import CheckResetCode
from application.identity.email_verification import EmailVerification
from application.identity.encrypt_legacy_totp import EncryptLegacyTotp
from application.identity.get_me import GetMe
from application.identity.login import Login
from application.identity.logout import Logout
from application.identity.purge_identity import PurgeIdentity
from application.identity.refresh_session import RefreshSession
from application.identity.register import NoticeCooldown, Register
from application.identity.request_password_reset import RequestPasswordReset
from application.identity.resend_code import ResendCode
from application.identity.reset_password import ResetPassword
from application.identity.totp_confirm import TotpConfirm
from application.identity.totp_disable import TotpDisable
from application.identity.totp_setup import TotpSetup
from application.identity.verify_email import VerifyEmail
from application.identity.verify_totp import VerifyTotpCode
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
from application.ports.accounts import AccountRepository
from shared.application.ports import PatCipher
from application.ports.audit import AuditRepository
from application.ports.projects import (
    ConnectionRateLimiter,
    ProjectRepository,
    ProviderGateway,
    ScheduleSync,
    ScheduleValidator,
)
from application.ports.clock import Clock
from shared.application.ports import EmailSender
from application.ports.identity import (
    EmailTemplates,
    AccessBlacklist,
    Cipher,
    CodeHasher,
    EmailCodeStore,
    LoginLockout,
    PasswordHasher,
    PasswordResetStore,
    RefreshSessionStore,
    TokenService,
    TotpService,
    UserRepository,
)
from infrastructure.backup.cron import ApschedulerCronValidator
from infrastructure.backup.schedule_sync import SchedulerJobsSync
from infrastructure.clock import SystemClock
from shared.infrastructure.config import settings
from shared.infrastructure.brevo import BrevoEmailSender
from infrastructure.email.templates import AegisEmailTemplates
from infrastructure.persistence.postgres.accounts_repository import PostgresAccountRepository
from infrastructure.persistence.postgres.audit_repository import PostgresAuditRepository
from infrastructure.persistence.postgres.email_codes_repository import PostgresEmailCodeRepository
from infrastructure.persistence.postgres.password_resets_repository import (
    PostgresPasswordResetRepository,
)
from infrastructure.persistence.postgres.projects_repository import PostgresProjectRepository
from infrastructure.persistence.postgres.refresh_sessions_repository import (
    PostgresRefreshSessionRepository,
)
from infrastructure.persistence.postgres.token_revocations_repository import (
    PostgresTokenRevocationRepository,
)
from infrastructure.persistence.postgres.users_repository import PostgresUserRepository
from infrastructure.providers.connection_limits import InMemoryConnectionLimiter
from infrastructure.providers.gateway import DefaultProviderGateway
from infrastructure.security.code_hasher import HmacCodeHasher
from infrastructure.security.jwt import JwtTokenService
from infrastructure.security.login_lockout import InMemoryLoginLockout
from infrastructure.security.passwords import Pbkdf2PasswordHasher
from shared.infrastructure.pat_cipher import FernetPatCipher
from infrastructure.security.totp import FernetTotpCipher, PyotpTotpService


class Container:
    def __init__(self) -> None:
        # Los adaptadores con estado en memoria se crean aquí y no de forma
        # perezosa: `cached_property` no tiene cerrojo y dos hilos podrían
        # crear dos instancias (dos fuentes de estado).
        self.clock: Clock = SystemClock()
        self.login_lockout: LoginLockout = InMemoryLoginLockout(self.clock)
        self.access_blacklist: AccessBlacklist = PostgresTokenRevocationRepository()
        self.owner_notices = NoticeCooldown(self.clock)
        self.connection_limits: ConnectionRateLimiter = InMemoryConnectionLimiter()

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

    # --- Identidad ---
    @cached_property
    def users(self) -> UserRepository:
        return PostgresUserRepository()

    @cached_property
    def password_hasher(self) -> PasswordHasher:
        return Pbkdf2PasswordHasher()

    @cached_property
    def tokens(self) -> TokenService:
        return JwtTokenService()

    @cached_property
    def refresh_sessions(self) -> RefreshSessionStore:
        return PostgresRefreshSessionRepository()

    @cached_property
    def totp(self) -> TotpService:
        return PyotpTotpService()

    @cached_property
    def totp_cipher(self) -> Cipher:
        return FernetTotpCipher()

    @cached_property
    def authenticate(self) -> Authenticate:
        return Authenticate(self.users, self.password_hasher)

    @cached_property
    def verify_totp(self) -> VerifyTotpCode:
        return VerifyTotpCode(self.users, self.totp_cipher, self.totp)

    @cached_property
    def login(self) -> Login:
        return Login(
            self.users,
            self.authenticate,
            self.login_lockout,
            self.verify_totp,
            self.refresh_sessions,
            self.log_action,
        )

    @cached_property
    def refresh_session(self) -> RefreshSession:
        return RefreshSession(self.refresh_sessions, self.users)

    @cached_property
    def logout(self) -> Logout:
        return Logout(self.refresh_sessions, self.tokens, self.access_blacklist)

    @cached_property
    def get_me(self) -> GetMe:
        return GetMe(self.users)

    @cached_property
    def totp_setup(self) -> TotpSetup:
        return TotpSetup(self.users, self.totp_cipher, self.totp, self.log_action)

    @cached_property
    def totp_confirm(self) -> TotpConfirm:
        return TotpConfirm(self.users, self.totp_cipher, self.totp, self.refresh_sessions,
                           self.log_action)

    @cached_property
    def totp_disable(self) -> TotpDisable:
        return TotpDisable(self.users, self.totp_cipher, self.totp, self.log_action)

    @cached_property
    def encrypt_legacy_totp(self) -> EncryptLegacyTotp:
        return EncryptLegacyTotp(self.users, self.totp_cipher)

    # --- Identidad: registro, verificación de correo y recuperación ---
    @cached_property
    def email_sender(self) -> EmailSender:
        return BrevoEmailSender()

    @cached_property
    def email_templates(self) -> EmailTemplates:
        return AegisEmailTemplates()

    @cached_property
    def code_hasher(self) -> CodeHasher:
        return HmacCodeHasher()

    @cached_property
    def email_codes(self) -> EmailCodeStore:
        return PostgresEmailCodeRepository()

    @cached_property
    def email_verification(self) -> EmailVerification:
        return EmailVerification(
            self.email_codes,
            self.users,
            self.code_hasher,
            self.email_sender,
            self.email_templates,
            self.clock,
            settings().email_code_ttl_minutes,
        )

    @cached_property
    def register(self) -> Register:
        return Register(
            self.users,
            self.password_hasher,
            self.email_verification,
            self.email_sender,
            self.email_templates,
            self.owner_notices,
            self.log_action,
        )

    @cached_property
    def verify_email(self) -> VerifyEmail:
        return VerifyEmail(self.email_verification, self.log_action)

    @cached_property
    def resend_code(self) -> ResendCode:
        return ResendCode(self.email_verification, self.log_action)

    @cached_property
    def password_resets(self) -> PasswordResetStore:
        return PostgresPasswordResetRepository()

    @cached_property
    def request_password_reset(self) -> RequestPasswordReset:
        return RequestPasswordReset(
            self.users,
            self.password_resets,
            self.code_hasher,
            self.email_sender,
            self.email_templates,
            self.clock,
            settings().email_code_ttl_minutes,
            self.log_action,
        )

    @cached_property
    def check_reset_code(self) -> CheckResetCode:
        return CheckResetCode(self.users, self.password_resets, self.code_hasher, self.clock,
                              self.log_action)

    @cached_property
    def reset_password(self) -> ResetPassword:
        return ResetPassword(
            self.users,
            self.password_resets,
            self.code_hasher,
            self.password_hasher,
            self.refresh_sessions,
            self.login_lockout,
            self.email_sender,
            self.email_templates,
            self.clock,
            self.log_action,
        )

    @cached_property
    def purge_identity(self) -> PurgeIdentity:
        return PurgeIdentity(self.password_resets, self.clock)

    # --- Cuentas ---
    @cached_property
    def accounts(self) -> AccountRepository:
        return PostgresAccountRepository()

    @cached_property
    def pat_cipher(self) -> PatCipher:
        return FernetPatCipher()

    @cached_property
    def create_account(self) -> CreateAccount:
        return CreateAccount(self.accounts, self.pat_cipher, self.log_action)

    @cached_property
    def get_account(self) -> GetAccount:
        return GetAccount(self.accounts, self.pat_cipher)

    @cached_property
    def list_accounts(self) -> ListAccounts:
        return ListAccounts(self.accounts, self.pat_cipher)

    @cached_property
    def update_account(self) -> UpdateAccount:
        return UpdateAccount(self.accounts, self.pat_cipher, self.log_action)

    @cached_property
    def delete_account(self) -> DeleteAccount:
        return DeleteAccount(self.accounts, self.log_action)

    @cached_property
    def reveal_pat(self) -> RevealPat:
        return RevealPat(self.accounts, self.pat_cipher)

    @cached_property
    def ensure_default_group(self) -> EnsureDefaultGroup:
        return EnsureDefaultGroup(self.accounts, self.create_account)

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
        return AccountResolver(self.accounts, self.ensure_default_group)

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
        return ImportProjects(self.provider_gateway, self.create_account, self.create_project,
                              self.log_action)

    def routers(self) -> list:
        """Routers en el orden en que se montan hoy (transitorio hasta AppModule)."""
        from presentation.http.routes import accounts, audit, auth, backups, import_projects
        from presentation.http.routes import projects

        return [auth.router, accounts.router, projects.router, import_projects.router,
                backups.router, audit.router]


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
