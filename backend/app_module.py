"""AppModule: la raíz de composición (como el AppModule de NestJS).

Crea los módulos una sola vez, en orden de dependencias, entrega sus
routers a `create_app()` y prepara el arranque (`prepare()`):

    shared → audit → accounts → identity → projects → backups

Solo lo importan `main.py`, `shared/presentation/dependencies.py` (para
`Depends(app_module)`) y las pruebas.
"""

from __future__ import annotations

import logging
import threading

from fastapi import APIRouter

from modules.accounts.accounts_module import AccountsModule
from modules.audit.audit_module import AuditModule
from modules.backups.backups_module import BackupsModule
from modules.identity.identity_module import IdentityModule
from modules.projects.projects_module import ProjectsModule
from shared.infrastructure import database as db_core
from shared.infrastructure.config import settings
from shared.shared_module import SharedModule


class AppModule:
    def __init__(self) -> None:
        self.shared = SharedModule()
        self.audit = AuditModule(self.shared)
        self.accounts = AccountsModule(self.shared, self.audit)
        self.identity = IdentityModule(self.shared, self.audit)
        self.projects = ProjectsModule(self.shared, self.audit, self.accounts)
        self.backups = BackupsModule(self.shared, self.audit, self.identity, self.projects)
        # Projects no conoce a backups: su ScheduleSync se conecta aquí.
        self.projects.schedule_sync.connect(self.backups.scheduler)

    def routers(self) -> list[APIRouter]:
        """Controllers en el orden en que se montan (el de siempre)."""
        return [
            self.identity.router,
            self.accounts.router,
            self.projects.router,
            self.projects.import_router,
            self.backups.router,
            self.backups.project_router,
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


def prepare() -> None:
    """Deja la base y el disco listos antes de servir (lo llama `main.run()`).

    En orden: migraciones, cifrado de secretos TOTP heredados, purga de
    retención, barrido de backups sin cifrar, copia fuera del sitio (si está
    activada) y trabajos de backup que quedaron a medias → `interrupted`.
    """
    log = logging.getLogger("main")
    db_core.init_db()
    settings().backup_dir.mkdir(parents=True, exist_ok=True)
    if settings().maintenance_mode:
        log.warning("Modo de mantenimiento activo; se omitieron tareas y escrituras de preparación.")
        return
    m = get_app_module()
    # Secretos TOTP guardados en claro por versiones anteriores: se cifran.
    encrypted = m.identity.encrypt_legacy_totp.execute()
    if encrypted:
        log.info("Secretos de 2FA cifrados en %d cuenta(s)", encrypted)
    m.backups.purge_retention.execute()
    removed = m.backups.sweep_plaintext.execute()
    if removed:
        log.warning("Se eliminaron backups temporales sin cifrar: %s", "; ".join(removed[:10]))

    if settings().offsite_enabled:
        try:
            result = m.backups.sync_offsite.execute()
            log.info("Copia remota al arranque: %d subido(s), %d en remoto, %d borrado(s), %d error(es)",
                     result["uploaded"], result["skipped"], result["deleted"], len(result["errors"]))
        except Exception:  # noqa: BLE001
            log.exception("Copia remota al arranque falló")

    # El proceso anterior murió con trabajos en curso: ya no van a terminar.
    m.backups.mark_interrupted_jobs.execute()
