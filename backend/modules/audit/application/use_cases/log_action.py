"""Caso de uso: registrar una acción en la auditoría."""

from __future__ import annotations

from modules.audit.application.ports import AuditRepository


class LogAction:
    def __init__(self, repo: AuditRepository):
        self._repo = repo

    def execute(
        self,
        accion: str,
        resultado: str,
        *,
        app_user_id: int | None = None,
        project_id: int | None = None,
        detalle: str | None = None,
    ) -> None:
        self._repo.add(accion, resultado, app_user_id, project_id, detalle)
