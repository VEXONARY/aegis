"""Caso de uso: descargar una copia del usuario, descifrada al vuelo."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from modules.audit.application.use_cases.log_action import LogAction
from modules.backups.application.ports import BackupFiles, BackupHistoryRepository
from modules.backups.domain.rules import download_filename
from shared.domain.errors import NotFound


@dataclass(frozen=True, slots=True)
class BackupDownload:
    filename: str
    chunks: Iterator[bytes]


class DownloadBackup:
    def __init__(self, history: BackupHistoryRepository, files: BackupFiles, log_action: LogAction):
        self._history = history
        self._files = files
        self._log_action = log_action

    def execute(self, user: dict, backup_id: int, file_format: str) -> BackupDownload:
        record = self._history.get_for_owner(backup_id, user["id"])
        if record is None or record.resultado != "ok":
            raise NotFound("Backup no encontrado.")
        dump = self._files.find_dump(record.ruta_archivo)
        if dump is None:
            raise NotFound("El archivo de backup ya no está disponible.")
        artifact = self._files.find_artifact(dump, file_format)
        if artifact is None:
            raise NotFound("El formato solicitado no está disponible.")

        self._log_action.execute("app_backup_descarga", "ok", app_user_id=user["id"],
                                 project_id=record.project_id,
                                 detalle=f"backup={backup_id}, formato={file_format}")
        return BackupDownload(
            filename=download_filename(record.slug, record.fecha, file_format),
            chunks=self._files.decrypted_chunks(artifact),
        )
