"""Caso de uso: al arrancar, borrar restos de backups sin cifrar."""

from __future__ import annotations

from modules.backups.application.ports import BackupFiles


class SweepPlaintextBackups:
    def __init__(self, files: BackupFiles):
        self._files = files

    def execute(self) -> list[str]:
        return self._files.sweep_plaintext()
