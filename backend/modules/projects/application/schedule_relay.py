"""`ScheduleSync` que reenvía a quien programa los backups.

Projects no conoce al módulo backups (backups depende de projects, no al
revés). ProjectsModule crea este relé y lo exporta como `schedule_sync`;
`app_module.py`, después de crear BackupsModule, lo conecta con el
scheduler de backups. Hasta entonces `resync()` no hace nada.
"""

from __future__ import annotations

from modules.projects.application.ports import ScheduleSync


class ScheduleSyncRelay:
    def __init__(self) -> None:
        self._target: ScheduleSync | None = None

    def connect(self, target: ScheduleSync) -> None:
        self._target = target

    def resync(self) -> None:
        if self._target is not None:
            self._target.resync()
