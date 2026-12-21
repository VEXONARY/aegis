"""Caso de uso: editar un proyecto del propietario."""

from __future__ import annotations

import json

from modules.audit.application.use_cases.log_action import LogAction
from modules.projects.application.account_resolver import AccountResolver
from modules.projects.application.messages import PROJECT_MISSING
from modules.projects.application.ports import ProjectRepository, ScheduleSync, ScheduleValidator
from modules.projects.domain import rules
from shared.application.ports import SecretCipher
from shared.domain.errors import InvalidInput


class UpdateProject:
    def __init__(
        self,
        repo: ProjectRepository,
        accounts: AccountResolver,
        cipher: SecretCipher,
        schedule_validator: ScheduleValidator,
        schedule_sync: ScheduleSync,
        log_action: LogAction,
    ):
        self._repo = repo
        self._accounts = accounts
        self._cipher = cipher
        self._schedule_validator = schedule_validator
        self._schedule_sync = schedule_sync
        self._log_action = log_action

    def execute(
        self,
        project_id: int,
        slug: str | None = None,
        nombre: str | None = None,
        account_id: int | None = None,
        connection: str | None = None,
        project_ref: str | None = None,
        activo: bool | None = None,
        schedule: str | None = None,
        provider: str | None = None,
        backup_options=None,
        owner_user_id: int | None = None,
        runner: str | None = None,
    ) -> None:
        """`None` conserva el valor actual, salvo `activo`, que reactiva el proyecto."""
        current = self._repo.get_record(project_id, owner_user_id)
        if current is None:
            raise InvalidInput(PROJECT_MISSING)

        if provider is not None:
            requested_provider = provider
        elif project_ref is not None and not project_ref.strip():
            # Vaciar explícitamente la referencia migra el proyecto a PostgreSQL
            # genérico; omitir el campo conserva el proveedor y la referencia.
            requested_provider = "postgres"
        else:
            requested_provider = current.provider
        new_provider = rules.validate_provider(requested_provider)
        new_runner = current.runner if runner is None else runner
        new_runner = _validate_runner(new_runner, new_provider)
        new_slug = (slug or "").strip() or current.slug
        if new_slug != current.slug:
            if not rules.SLUG_RE.match(new_slug):
                raise InvalidInput("Slug inválido.")
            if len(new_slug) > rules.MAX_SLUG_LENGTH:
                raise InvalidInput(f"El slug no puede superar los {rules.MAX_SLUG_LENGTH} caracteres.")
            if self._repo.slug_taken(new_slug, exclude_id=project_id):
                raise InvalidInput(f"Ya existe un proyecto con el slug '{new_slug}'.")

        new_connection_sealed = current.connection_sealed
        if connection and connection.strip():
            rules.validate_connection(connection.strip())
            new_connection_sealed = self._cipher.seal(connection.strip())

        new_project_ref = (
            (project_ref or "").strip() if project_ref is not None else current.project_ref
        )
        if new_provider == "supabase" and not new_project_ref:
            raise InvalidInput(rules.SUPABASE_REF_REQUIRED)
        if new_provider == "postgres":
            # Los proyectos genéricos no tienen referencia de Supabase.
            new_project_ref = ""

        if new_runner == "device":
            stored_connection = (
                connection.strip() if connection and connection.strip()
                else self._cipher.unseal(current.connection_sealed)
            )
            rules.validate_connection(stored_connection)
            new_connection_sealed = self._cipher.seal(rules.without_connection_password(stored_connection))
        elif current.runner == "device":
            server_connection = (
                connection.strip() if connection and connection.strip()
                else self._cipher.unseal(current.connection_sealed)
            )
            if not rules.connection_has_password(server_connection):
                raise InvalidInput("Vuelve a indicar la contraseña para ejecutar las copias en el servidor.")

        new_account_id = current.account_id
        if account_id is not None:
            new_account_id = self._accounts.resolve(account_id, new_provider, owner_user_id)
        elif new_provider != current.provider:
            # Al cambiar de proveedor sin indicar cuenta, se resuelve una
            # compatible (grupo por defecto para PostgreSQL directo).
            new_account_id = self._accounts.resolve(None, new_provider, owner_user_id)

        if backup_options is None:
            new_backup_options = current.backup_options_raw
        else:
            options = rules.validate_backup_options(backup_options, new_provider)
            new_backup_options = json.dumps(options) if options else None

        new_schedule = (
            rules.validate_schedule(schedule, self._schedule_validator.check)
            if schedule is not None
            else current.schedule
        )
        self._repo.update(
            project_id,
            slug=new_slug,
            nombre=(nombre or "").strip() or current.nombre,
            provider=new_provider,
            account_id=new_account_id,
            connection_sealed=new_connection_sealed,
            project_ref=new_project_ref,
            backup_options=new_backup_options,
            activo=1 if activo is None else int(activo),
            schedule=new_schedule,
            runner=new_runner,
        )
        self._schedule_sync.resync()
        self._log_action.execute(
            "app_proyecto_editar", "ok", app_user_id=owner_user_id, project_id=project_id,
        )


def _validate_runner(runner: str, provider: str) -> str:
    value = (runner or "server").strip().lower()
    if value not in {"server", "device"}:
        raise InvalidInput("Ejecutor inválido. Usa 'server' o 'device'.")
    if value == "device" and provider != "postgres":
        raise InvalidInput("Las conexiones desde el dispositivo requieren PostgreSQL directo.")
    return value
