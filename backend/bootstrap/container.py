"""Raíz de composición: construye adaptadores y casos de uso una sola vez."""

from __future__ import annotations

import threading

from modules.accounts.accounts_module import AccountsModule
from modules.audit.audit_module import AuditModule
from modules.identity.identity_module import IdentityModule
from modules.projects.projects_module import ProjectsModule
from shared.shared_module import SharedModule


class Container:
    def __init__(self) -> None:
        # Transitorio: AppModule sustituye al contenedor en el siguiente commit.
        self.shared = SharedModule()
        self.audit = AuditModule(self.shared)
        self.accounts = AccountsModule(self.shared, self.audit)
        self.identity = IdentityModule(self.shared, self.audit)
        self.projects = ProjectsModule(self.shared, self.audit, self.accounts)

    def routers(self) -> list:
        """Routers en el orden en que se montan hoy."""
        from modules.backups.presentation import controller as backups

        return [self.identity.router, self.accounts.router, self.projects.router,
                self.projects.import_router, backups.router, self.audit.router]


_container: Container | None = None
_container_lock = threading.Lock()


def get_container() -> Container:
    """Instancia única, creada al primer uso (también con peticiones concurrentes)."""
    global _container
    if _container is None:
        with _container_lock:
            if _container is None:
                _container = Container()
    return _container


def reset_container() -> None:
    """Descarta la instancia (las pruebas parten de estado limpio)."""
    global _container
    with _container_lock:
        _container = None
