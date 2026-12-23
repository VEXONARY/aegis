"""Caso de uso: ¿puede Aegis conectarse ahora mismo a una base guardada?"""

from __future__ import annotations

from dataclasses import dataclass

from modules.projects.application.ports import ProjectRepository, ProviderGateway
from modules.projects.application.use_cases.get_project import GetProject

# Segundos máximos para comprobar una base desde la lista (más corto que la prueba manual).
CONNECTION_STATUS_TIMEOUT = 8


@dataclass(frozen=True, slots=True)
class ConnectionStatusResult:
    estado: str
    detalle: str
    server_version: str | None
    latency_ms: float | None


class ConnectionStatus:
    def __init__(self, repo: ProjectRepository, get_project: GetProject, gateway: ProviderGateway):
        self._repo = repo
        self._get_project = get_project
        self._gateway = gateway

    def execute(self, user: dict, project_id: int) -> ConnectionStatusResult:
        project = self._get_project.execute(user, project_id)
        if project.runner == "device":
            return ConnectionStatusResult(
                "sin_comprobar",
                "Esta conexión se comprueba desde el dispositivo que ejecuta las copias.",
                None,
                None,
            )
        connection = self._repo.get_connection(project_id, user["id"]) or ""
        result = self._gateway.test_connection(
            project.provider, connection, CONNECTION_STATUS_TIMEOUT
        )
        if not result.checked:
            estado = "sin_comprobar"
        else:
            estado = "conectada" if result.ok else "desconectada"
        return ConnectionStatusResult(estado, result.detalle, result.server_version, result.latency_ms)
