"""AppModule: la raíz de composición (como el AppModule de NestJS).

Crea los módulos una sola vez, en orden de dependencias, y entrega sus
routers a `create_app()`:

    shared → audit → accounts → identity → projects

Solo lo importan `main.py`, `shared/presentation/dependencies.py` (para
`Depends(app_module)`) y las pruebas.
"""

from __future__ import annotations

import threading

from fastapi import APIRouter

from modules.accounts.accounts_module import AccountsModule
from modules.audit.audit_module import AuditModule
from modules.backups.infrastructure import scheduler as backups_scheduler
from modules.backups.presentation import controller as backups_controller
from modules.identity.identity_module import IdentityModule
from modules.projects.projects_module import ProjectsModule
from shared.shared_module import SharedModule


class AppModule:
    def __init__(self) -> None:
        self.shared = SharedModule()
        self.audit = AuditModule(self.shared)
        self.accounts = AccountsModule(self.shared, self.audit)
        self.identity = IdentityModule(self.shared, self.audit)
        self.projects = ProjectsModule(self.shared, self.audit, self.accounts)
        # Transitorio: la Task 9 lo conecta con el scheduler de BackupsModule.
        self.projects.schedule_sync.connect(backups_scheduler)

    def routers(self) -> list[APIRouter]:
        """Controllers en el orden en que se montan (el de siempre)."""
        return [
            self.identity.router,
            self.accounts.router,
            self.projects.router,
            self.projects.import_router,
            # Transitorio: la Task 9 lo pasa a BackupsModule.
            backups_controller.router,
            self.audit.router,
        ]


_app_module: AppModule | None = None
_app_module_lock = threading.Lock()


def get_app_module() -> AppModule:
    """Instancia única, creada al primer uso (también con peticiones concurrentes)."""
    global _app_module
    if _app_module is None:
        with _app_module_lock:
            if _app_module is None:
                _app_module = AppModule()
    return _app_module


def reset_app_module() -> None:
    """Descarta la instancia (las pruebas parten de estado limpio)."""
    global _app_module
    with _app_module_lock:
        _app_module = None
