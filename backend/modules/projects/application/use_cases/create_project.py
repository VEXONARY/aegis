"""Caso de uso: dar de alta un proyecto (PostgreSQL genérico o Supabase)."""

from __future__ import annotations

import json

from modules.audit.application.use_cases.log_action import LogAction
from modules.projects.application.account_resolver import AccountResolver
from modules.projects.application.ports import ProjectRepository, ScheduleSync, ScheduleValidator
from modules.projects.domain import rules
from shared.application.ports import SecretCipher
from shared.domain.errors import InvalidInput


class CreateProject:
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
        slug: str,
        nombre: str,
        account_id: int | None,
        connection: str,
        project_ref: str = "",
        schedule: str | None = None,
        provider: str | None = None,
        backup_options=None,
        owner_user_id: int | None = None,
        runner: str = "server",
        *,
        audit: bool = True,
        sync: bool = True,
    ) -> int:
        """Sin `audit`/`sync` no escribe auditoría ni reprograma los backups."""
        raw_slug = slug
        slug = slug.strip()
        nombre = (nombre or "").strip()
        connection = (connection or "").strip()
        project_ref = (project_ref or "").strip()
        explicit_provider = (provider or "").strip().lower()
        provider = rules.validate_provider(
            explicit_provider or ("supabase" if project_ref else "postgres")
        )
        runner = _validate_runner(runner, provider)
        schedule = rules.validate_schedule(schedule, self._schedule_validator.check)
        if not slug:
            slug = rules.slugify(nombre)
        if not rules.SLUG_RE.match(slug):
            raise InvalidInput(
                "Slug inválido. Usa solo minúsculas, números, guiones o guiones bajos "
                "(debe empezar por letra o número)."
            )
        if len(slug) > rules.MAX_SLUG_LENGTH:
            raise InvalidInput(f"El slug no puede superar los {rules.MAX_SLUG_LENGTH} caracteres.")
        if not nombre or not connection:
            raise InvalidInput("Nombre y cadena de conexión son obligatorios.")
        rules.validate_connection(connection)
        if runner == "device":
            connection = rules.without_connection_password(connection)
        if provider == "supabase" and not project_ref:
            raise InvalidInput(rules.SUPABASE_REF_REQUIRED)
        existing = self._repo.slug_owner(slug)
        if existing is not None:
            _, existing_owner = existing
            if owner_user_id is None or existing_owner == owner_user_id:
                raise InvalidInput(f"Ya existe un proyecto con el slug '{slug}'.")
            suffix = f"-u{owner_user_id}"
            slug = slug[:rules.MAX_SLUG_LENGTH - len(suffix)] + suffix
            if self._repo.slug_taken(slug):
                raise InvalidInput("Ya existe un proyecto con un slug equivalente.")

        account_id = self._accounts.resolve(account_id, provider, owner_user_id)
        options = rules.validate_backup_options(backup_options, provider)
        project_id = self._repo.add(
            slug=slug,
            nombre=nombre,
            provider=provider,
            account_id=account_id,
            connection_sealed=self._cipher.seal(connection),
            project_ref=project_ref,
            backup_options=json.dumps(options) if options else None,
            schedule=schedule,
            owner_user_id=owner_user_id,
            runner=runner,
        )
        if sync:
            self._schedule_sync.resync()
        if audit:
            self._log_action.execute(
                "app_proyecto_crear", "ok", app_user_id=owner_user_id,
                project_id=project_id, detalle=f"slug '{raw_slug.strip()}'",
            )
        return project_id


def _validate_runner(runner: str | None, provider: str) -> str:
    value = (runner or "server").strip().lower()
    if value not in {"server", "device"}:
        raise InvalidInput("Ejecutor inválido. Usa 'server' o 'device'.")
    if value == "device" and provider != "postgres":
        raise InvalidInput("Las conexiones desde el dispositivo requieren PostgreSQL directo.")
    return value
