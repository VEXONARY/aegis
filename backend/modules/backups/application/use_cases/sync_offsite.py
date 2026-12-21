"""Caso de uso: subir las copias cifradas nuevas al destino fuera del sitio."""

from __future__ import annotations

from modules.backups.application.ports import OffsiteStorage


class SyncOffsite:
    def __init__(self, offsite: OffsiteStorage):
        self._offsite = offsite

    def execute(self) -> dict:
        return self._offsite.sync_new_backups()
