"""Consulta de los proyectos de una cuenta Supabase (la usan la lista de
importables y la importación)."""

from __future__ import annotations

from modules.projects.application.ports import ProviderGateway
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
