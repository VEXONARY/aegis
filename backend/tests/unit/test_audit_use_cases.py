"""Casos de uso de auditoría con un repositorio en memoria."""

from __future__ import annotations

from modules.audit.application.use_cases.list_audit import ListAudit
from modules.audit.application.use_cases.log_action import LogAction
from modules.audit.domain.entities import AuditEntry


class FakeAuditRepository:
    """Repositorio en memoria: `owners` asigna propietario a cada proyecto."""

    def __init__(self, owners: dict[int, int] | None = None):
        self.entries: list[AuditEntry] = []
        self.owners = owners or {}

    def add(self, accion, resultado, app_user_id, project_id, detalle) -> None:
        self.entries.append(AuditEntry(
            id=len(self.entries) + 1, timestamp="2026-12-19 10:00:00",
            app_user_id=app_user_id, project_id=project_id, accion=accion,
            resultado=resultado, detalle=detalle, app_user=None, project_slug=None,
        ))

    def _visibles(self, owner_user_id):
        if owner_user_id is None:
            return list(self.entries)
        return [
            e for e in self.entries
            if self.owners.get(e.project_id) == owner_user_id
            or (e.project_id is None and e.app_user_id == owner_user_id)
        ]

    def list(self, limit, offset, owner_user_id):
        return self._visibles(owner_user_id)[offset:offset + limit]

    def count(self, owner_user_id):
        return len(self._visibles(owner_user_id))

    def purge_older_than(self, days):
        return 0


def test_log_action_guarda_la_entrada():
    repo = FakeAuditRepository()
    LogAction(repo).execute("app_login", "error", app_user_id=7, detalle="clave incorrecta")

    [entry] = repo.entries
    assert (entry.accion, entry.resultado, entry.app_user_id, entry.project_id, entry.detalle) == (
        "app_login", "error", 7, None, "clave incorrecta",
    )


def test_list_audit_filtra_por_propietario():
    repo = FakeAuditRepository(owners={10: 1, 20: 2})
    log = LogAction(repo)
    log.execute("propia", "ok", app_user_id=1)
    log.execute("proyecto_propio", "ok", project_id=10)
    log.execute("ajena", "ok", app_user_id=2)
    log.execute("proyecto_ajeno", "ok", app_user_id=1, project_id=20)

    entries, total = ListAudit(repo).execute({"id": 1, "rol": "viewer"}, limit=50, offset=0)

    assert [e.accion for e in entries] == ["propia", "proyecto_propio"]
    assert total == 2


def test_list_audit_filtra_tambien_al_admin():
    """Hoy la ruta filtra por propietario sin excepción para el rol admin."""
    repo = FakeAuditRepository()
    LogAction(repo).execute("de_otro", "ok", app_user_id=2)

    entries, total = ListAudit(repo).execute({"id": 1, "rol": "admin"}, limit=50, offset=0)

    assert entries == [] and total == 0


def test_list_audit_pagina_y_cuenta_el_total():
    repo = FakeAuditRepository()
    for i in range(5):
        LogAction(repo).execute(f"a{i}", "ok", app_user_id=1)

    entries, total = ListAudit(repo).execute({"id": 1, "rol": "viewer"}, limit=2, offset=2)

    assert [e.accion for e in entries] == ["a2", "a3"]
    assert total == 5
