"""Caso de uso: eliminar una cuenta que no tenga proyectos."""

from __future__ import annotations

from modules.audit.application.use_cases.log_action import LogAction
from modules.accounts.application.ports import AccountRepository
from shared.domain.errors import InvalidInput, NotFound


class DeleteAccount:
    def __init__(self, repo: AccountRepository, log_action: LogAction):
        self._repo = repo
        self._log_action = log_action

    def execute(
        self, account_id: int, owner_user_id: int | None = None, *, audit: bool = True
    ) -> None:
        if self._repo.get(account_id, owner_user_id) is None:
            raise NotFound("Cuenta no encontrada.")
        if self._repo.count_projects(account_id, owner_user_id) > 0:
            raise InvalidInput(
                "No se puede eliminar: la cuenta tiene proyectos asociados. "
                "Elimina primero (o reasigna) sus proyectos."
            )
        self._repo.delete(account_id, owner_user_id)
        if audit:
            self._log_action.execute(
                "app_cuenta_eliminar", "ok", app_user_id=owner_user_id,
                detalle=f"cuenta id {account_id}",
            )
