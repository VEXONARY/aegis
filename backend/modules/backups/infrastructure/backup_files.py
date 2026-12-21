"""Adaptador `BackupFiles`: los archivos cifrados bajo BACKUP_DIR."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from modules.backups.infrastructure import cleanup
from shared.infrastructure import crypto
from shared.infrastructure.config import settings


class LocalBackupFiles:
    def find_dump(self, ruta_archivo: str | None) -> Path | None:
        dump_path = Path(ruta_archivo or "")
        try:
            dump_path = dump_path.resolve(strict=True)
            dump_path.relative_to(self._root())
        except (OSError, ValueError):
            return None
        if not dump_path.name.endswith(".dump.enc"):
            return None
        return dump_path

    def find_artifact(self, dump: Path, file_format: str) -> Path | None:
        artifact = dump if file_format == "dump" else dump.with_name(
            dump.name.removesuffix(".dump.enc") + ".sql.enc"
        )
        try:
            artifact = artifact.resolve(strict=True)
            artifact.relative_to(self._root())
        except (OSError, ValueError):
            return None
        if not artifact.is_file():
            return None
        return artifact

    def decrypted_chunks(self, artifact: Path) -> Iterator[bytes]:
        return crypto.iter_decrypted_file(artifact)

    def sweep_plaintext(self) -> list[str]:
        return cleanup.sweep_plaintext_backups()

    @staticmethod
    def _root() -> Path:
        return Path(settings().backup_dir).resolve()
