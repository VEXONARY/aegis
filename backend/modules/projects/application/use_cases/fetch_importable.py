"""Caso de uso: proyectos de Supabase que aún se pueden importar."""

from __future__ import annotations

from modules.projects.application.messages import PAT_REQUIRED
from modules.projects.application.ports import ProjectRepository, ProviderGateway
from shared.domain.errors import BadGateway, InvalidInput

SUPABASE_UNREACHABLE = "No se pudo consultar a Supabase. Inténtalo de nuevo."


def list_supabase_projects(gateway: ProviderGateway, pat: str) -> list[dict]:
    """Proyectos del PAT; un fallo inesperado se informa sin detalles internos."""
    try:
        return gateway.list_supabase_projects(pat)
    except InvalidInput:
        raise
    except Exception:  # noqa: BLE001 - nunca se exponen detalles de red
        raise BadGateway(SUPABASE_UNREACHABLE) from None


class FetchImportable:
    def __init__(self, repo: ProjectRepository, gateway: ProviderGateway):
        self._repo = repo
        self._gateway = gateway

    def execute(self, owner_user_id: int, pat: str) -> tuple[list[dict], int]:
        """Devuelve (disponibles, cuántos ya están importados)."""
        if not pat:
            raise InvalidInput(PAT_REQUIRED)
        projects = list_supabase_projects(self._gateway, pat)
        # Solo cuentan los proyectos ACTIVOS: los eliminados (archived/activo=0)
        # liberan su ref y pueden volver a importarse.
        existing_refs = {p.project_ref for p in self._repo.list(True, None, owner_user_id)}
        available = [p for p in projects if p["ref"] not in existing_refs]
        return available, len(projects) - len(available)
