"""Cadena de conexión a partir de la petición: URI o campos tipo pgAdmin."""

from __future__ import annotations

from modules.projects.application.ports import ProjectRepository, ProviderGateway
from shared.domain.errors import InvalidInput


class ResolveConnection:
    def __init__(self, repo: ProjectRepository, gateway: ProviderGateway):
        self._repo = repo
        self._gateway = gateway

    def execute(
        self,
        payload: dict,
        *,
        owner_user_id: int | None,
        project_id: int | None = None,
        allow_empty: bool = False,
    ) -> str | None:
        """Con `project_id`, unas credenciales de servidor vacías reutilizan
        la contraseña guardada solo si el proyecto pertenece al propietario.

        Un cambio explícito al ejecutor `device` no recupera la contraseña del
        servidor. La credencial que se guarda en Android no forma parte de esta
        petición.

        Sin `allow_empty`, una conexión vacía es un error.
        """
        requested_runner = str(payload.get("runner") or "").strip().lower()
        if project_id and requested_runner != "device":
            payload = self._with_stored_password(payload, project_id, owner_user_id)
        connection = self._from_payload(payload, allow_empty=allow_empty)
        if not allow_empty and not connection:
            raise InvalidInput("Debes indicar una conexión.")
        return connection

    def _with_stored_password(self, payload: dict, project_id: int, owner_user_id) -> dict:
        fields = payload.get("connection_fields")
        if not (isinstance(fields, dict) and not (fields.get("password") or "").strip()):
            return payload
        current = self._repo.get(project_id, owner_user_id)
        if current is None or current.provider != "postgres":
            return payload
        try:
            password = self._gateway.stored_password(
                self._repo.get_connection(project_id, owner_user_id) or ""
            )
        except ValueError:
            return payload
        if password:
            return {**payload, "connection_fields": {**fields, "password": password}}
        return payload

    def _from_payload(self, data: dict, *, allow_empty: bool) -> str | None:
        """Acepta URI legacy o campos estructurados tipo pgAdmin."""
        connection = (data.get("connection") or "").strip()
        fields = data.get("connection_fields")
        if connection and fields:
            raise InvalidInput("Envía la conexión como URI o como campos estructurados, no ambos.")
        if connection:
            return connection
        if isinstance(fields, dict):
            host = (fields.get("host") or "").strip()
            dbname = (fields.get("maintenance_db") or fields.get("dbname") or fields.get("database") or "").strip()
            username = (fields.get("username") or fields.get("user") or "").strip()
            password = fields.get("password")
            sslmode = (fields.get("sslmode") or "").strip()
            port = fields.get("port", 5432)
            if allow_empty and not any([host, dbname, username, password, sslmode, str(port).strip() not in ("", "5432")]):
                return None
            if not host or not dbname:
                raise InvalidInput("Host y base de datos de mantenimiento son obligatorios.")
            try:
                return self._gateway.build_dsn(
                    host=host,
                    port=port,
                    dbname=dbname,
                    username=username or None,
                    password=password if password not in (None, "") else None,
                    sslmode=sslmode or None,
                )
            except ValueError as exc:
                raise InvalidInput(str(exc)) from exc
        if allow_empty:
            return None
        return ""
