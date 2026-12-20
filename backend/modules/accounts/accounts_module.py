"""AccountsModule: cuentas o grupos de conexión (Supabase con PAT o PostgreSQL directo).

imports:     SharedModule (pat_cipher), AuditModule (log_action)
providers:   PostgresAccountRepository
exports:     create_account, get_account, list_accounts, update_account,
             delete_account, reveal_pat, ensure_default_group
             repository (lo usa el módulo projects para resolver la cuenta)
controller:  presentation/controller.py (/api/accounts)
"""

from __future__ import annotations

from modules.accounts.application.ports import AccountRepository
from modules.accounts.application.use_cases.create_account import CreateAccount
from modules.accounts.application.use_cases.delete_account import DeleteAccount
from modules.accounts.application.use_cases.ensure_default_group import EnsureDefaultGroup
from modules.accounts.application.use_cases.get_account import GetAccount
from modules.accounts.application.use_cases.list_accounts import ListAccounts
from modules.accounts.application.use_cases.reveal_pat import RevealPat
from modules.accounts.application.use_cases.update_account import UpdateAccount
from modules.accounts.infrastructure.accounts_repository import PostgresAccountRepository
from modules.accounts.presentation import controller
from modules.audit.audit_module import AuditModule
from shared.shared_module import SharedModule


class AccountsModule:
    def __init__(self, shared: SharedModule, audit: AuditModule) -> None:
        self.repository: AccountRepository = PostgresAccountRepository()
        cipher = shared.pat_cipher

        self.create_account = CreateAccount(self.repository, cipher, audit.log_action)
        self.get_account = GetAccount(self.repository, cipher)
        self.list_accounts = ListAccounts(self.repository, cipher)
        self.update_account = UpdateAccount(self.repository, cipher, audit.log_action)
        self.delete_account = DeleteAccount(self.repository, audit.log_action)
        self.reveal_pat = RevealPat(self.repository, cipher)
        self.ensure_default_group = EnsureDefaultGroup(self.repository, self.create_account)

        self.router = controller.router
