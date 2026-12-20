"""Fachada temporal: se elimina en la Task 9.

`blacklist` delega en la lista negra de AppModule (persistente en
PostgreSQL), para que haya una sola fuente de estado. Las clases se
reexportan desde su nueva ubicación.
"""

from __future__ import annotations

from modules.identity.infrastructure.access_blacklist import AccessBlacklist
from modules.identity.infrastructure.token_revocations_repository import (
    PostgresTokenRevocationRepository as PersistentAccessBlacklist,
)
from services._composition import get_app_module

__all__ = ["AccessBlacklist", "PersistentAccessBlacklist", "blacklist"]


class _ContainerBlacklist:
    def revoke(self, jti: str, exp: int) -> None:
        get_app_module().identity.access_blacklist.revoke(jti, exp)

    def is_revoked(self, jti: str | None) -> bool:
        return get_app_module().identity.access_blacklist.is_revoked(jti)


blacklist = _ContainerBlacklist()
