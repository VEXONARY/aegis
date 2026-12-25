"""Valida y registra un respaldo enviado por la app Android."""

from __future__ import annotations

import re
from pathlib import Path

from modules.audit.application.use_cases.log_action import LogAction
from modules.backups.application.ports import BackupHistoryRepository, DeviceBackupStore, OffsiteStorage
from modules.projects.application.use_cases.get_project import GetProject
from shared.domain.errors import InvalidInput


class ReceiveDeviceBackup:
    REQUEST_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,128}$")

    def __init__(self, projects: GetProject, history: BackupHistoryRepository,
                 log_action: LogAction, offsite: OffsiteStorage, store: DeviceBackupStore):
        self._projects = projects
        self._history = history
        self._log_action = log_action
        self._offsite = offsite
        self._store = store

    def execute(self, user: dict, project_id: int, source: Path,
                pg_dump_version: str = "desconocida", device_request_key: str | None = None) -> int:
        project = self._projects.execute(user, project_id)
        if project.runner != "device":
            raise InvalidInput("El proyecto no está configurado para copias desde Android.")
        request_key = (device_request_key or "").strip() or None
        if request_key and not self.REQUEST_KEY_PATTERN.fullmatch(request_key):
            raise InvalidInput("La clave de la solicitud de copia no es válida.")
        if request_key:
            existing_id = self._history.find_device_request(project.id, request_key)
            if existing_id is not None:
                return existing_id
        result = (
            self._store.store(source, project.id, project.slug, request_key)
            if request_key
            else self._store.store(source, project.id, project.slug)
        )
        if not result.ok or not result.ruta_archivo:
            raise InvalidInput(result.detalle or "El archivo de copia no es válido.")
        history_id = self._history.record(
            project.id, "ok", tamaño_archivo=result.tamaño_archivo,
            ruta_archivo=result.ruta_archivo,
            detalle=f"Copia Android completada con {pg_dump_version[:80]}.",
            origen="device",
            device_request_key=request_key,
        )
        self._log_action.execute(
            "app_backup", "ok", app_user_id=user["id"], project_id=project.id,
            detalle=f"origen=device; history={history_id}",
        )
        self._offsite.sync_new_backups()
        return history_id
