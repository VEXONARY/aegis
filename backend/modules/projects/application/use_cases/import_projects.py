"""Caso de uso: importar proyectos de Supabase con su PAT."""

from __future__ import annotations

from dataclasses import dataclass

from modules.accounts.application.use_cases.create_account import CreateAccount
from modules.audit.application.use_cases.log_action import LogAction
from modules.projects.application.ports import ProviderGateway
from modules.projects.application.use_cases.create_project import CreateProject
from modules.projects.application.messages import PAT_REQUIRED
from modules.projects.application.use_cases.fetch_importable import list_supabase_projects
from shared.domain.errors import InvalidInput

DEFAULT_ACCOUNT_NAME = "Importada desde móvil"


@dataclass(frozen=True, slots=True)
class ImportResult:
    created: int
    errors: list[str]
    account_name: str


class ImportProjects:
    def __init__(
        self,
        gateway: ProviderGateway,
        create_account: CreateAccount,
        create_project: CreateProject,
        log_action: LogAction,
    ):
        self._gateway = gateway
        self._create_account = create_account
        self._create_project = create_project
        self._log_action = log_action

    def execute(
        self,
        owner_user_id: int,
        *,
        pat: str,
        selected: list,
        account_name: str,
        db_password: str | None,
        pooler_mode: str,
        test_connection: bool,
    ) -> ImportResult:
        if pooler_mode not in ("session", "transaction"):
            pooler_mode = "session"
        if not pat:
            raise InvalidInput(PAT_REQUIRED)
        if not selected:
            raise InvalidInput("Debes seleccionar al menos un proyecto.")
        all_projects = list_supabase_projects(self._gateway, pat)

        account_name = account_name or DEFAULT_ACCOUNT_NAME
        try:
            account_id = self._create_account.execute(
                account_name, pat, provider="supabase", owner_user_id=owner_user_id, audit=False
            )
        except InvalidInput as exc:
            raise InvalidInput(f"Error al crear cuenta: {exc}") from exc

        created = 0
        errors: list[str] = []
        for ref in selected:
            project_data = next((p for p in all_projects if p["ref"] == ref), None)
            if not project_data:
                errors.append(f"Proyecto {ref[:8]}... no encontrado")
                continue
            try:
                connection = self._gateway.get_supabase_connection(pat, ref, pooler_mode, db_password)
            except Exception:  # noqa: BLE001 - se informa como error del proyecto
                connection = None
            if not connection:
                errors.append(f"{project_data['name']}: no se pudo obtener la connection string")
                continue

            if test_connection:
                ok_test, detail_test = self._gateway.test_supabase_connection(connection)
                if not ok_test:
                    errors.append(f"{project_data['name']}: conexión fallida — {detail_test}")
                    continue
            slug = project_data["name"].lower().replace(" ", "-").replace("_", "-")[:30]
            try:
                self._create_project.execute(
                    slug=slug, nombre=project_data["name"], account_id=account_id,
                    connection=connection, project_ref=ref, provider="supabase",
                    owner_user_id=owner_user_id, audit=False, sync=False,
                )
                created += 1
            except InvalidInput as exc:
                errors.append(f"{project_data['name']}: {exc}")

        self._log_action.execute(
            "mobile_import_supabase",
            "ok", app_user_id=owner_user_id,
            detalle=f"{created} proyectos importados, {len(errors)} errores, "
                    + f"cuenta {account_name}",
        )
        return ImportResult(created, errors, account_name)
