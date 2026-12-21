"""Caso de uso: probar una conexión antes de guardarla."""

from __future__ import annotations

from modules.projects.application.ports import ConnectionRateLimiter, ProjectRepository, ProviderGateway
from modules.projects.application.use_cases.resolve_connection import ResolveConnection
from modules.projects.domain.entities import ConnectionTest
from shared.domain.errors import InvalidInput, RateLimited

TOO_MANY_TESTS = "Probaste muchas conexiones seguidas. Espera un minuto y vuelve a intentarlo."


class TestConnection:
    def __init__(
        self,
        limiter: ConnectionRateLimiter,
        resolve_connection: ResolveConnection,
        gateway: ProviderGateway,
        repository: ProjectRepository | None = None,
    ):
        self._limiter = limiter
        self._resolve_connection = resolve_connection
        self._gateway = gateway
        self._repository = repository

    def execute(self, user: dict, payload: dict) -> ConnectionTest:
        # Cada prueba conecta a un host elegido por el usuario: se limita antes de nada.
        if not self._limiter.allow(user["id"]):
            raise RateLimited(TOO_MANY_TESTS)
        project_id = _project_id(payload.get("project_id"))
        if (payload.get("runner") or "server").strip().lower() == "device":
            raise InvalidInput("Esta conexión se comprueba desde el dispositivo Android.")
        if project_id is not None and self._repository is not None:
            project = self._repository.get(project_id, user["id"])
            if project is not None and project.runner == "device":
                raise InvalidInput("Esta conexión se comprueba desde el dispositivo Android.")
        provider_name = payload.get("provider") or "postgres"
        connection = self._resolve_connection.execute(
            payload, owner_user_id=user["id"], project_id=project_id
        )
        return self._gateway.test_connection(provider_name, connection)


def _project_id(value) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
