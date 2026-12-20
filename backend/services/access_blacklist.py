"""Fachada temporal: se elimina en la Task 8.

`blacklist` delega en la lista negra del contenedor (persistente en
PostgreSQL), para que haya una sola fuente de estado. Las clases se
reexportan desde su nueva ubicación.
"""

from __future__ import annotations

from services._composition import get_container
from modules.identity.infrastructure.token_revocations_repository import (
    PostgresTokenRevocationRepository as PersistentAccessBlacklist,
)
from modules.identity.infrastructure.access_blacklist import AccessBlacklist

__all__ = ["AccessBlacklist", "PersistentAccessBlacklist", "blacklist"]


class _ContainerBlacklist:
    def revoke(self, jti: str, exp: int) -> None:
        get_container().identity.access_blacklist.revoke(jti, exp)

    def is_revoked(self, jti: str | None) -> bool:
        return get_container().identity.access_blacklist.is_revoked(jti)


blacklist = _ContainerBlacklist()
