"""Revocación de access tokens: la limpieza no debe costar una escritura por petición."""

import time


def _count_deletes(monkeypatch):
    import psycopg

    seen = {"delete": 0}
    original = psycopg.Connection.execute

    def execute(self, query, *args, **kwargs):
        if "DELETE FROM access_token_revocations" in str(query):
            seen["delete"] += 1
        return original(self, query, *args, **kwargs)

    monkeypatch.setattr(psycopg.Connection, "execute", execute)
    return seen


def test_revocado_sigue_bloqueado_y_vigente_no(db):
    from modules.identity.infrastructure.token_revocations_repository import (
        PostgresTokenRevocationRepository as PersistentAccessBlacklist,
    )

    blacklist = PersistentAccessBlacklist()
    blacklist.revoke("revocado", int(time.time()) + 600)

    assert blacklist.is_revoked("revocado") is True
    assert blacklist.is_revoked("otro") is False


def test_revocado_expirado_no_cuenta_aunque_no_se_haya_limpiado(db):
    from modules.identity.infrastructure.token_revocations_repository import (
        PostgresTokenRevocationRepository as PersistentAccessBlacklist,
    )

    blacklist = PersistentAccessBlacklist()
    blacklist.revoke("viejo", int(time.time()) - 5)

    assert blacklist.is_revoked("viejo") is False


def test_limpia_expirados_como_mucho_una_vez_por_minuto(db, monkeypatch):
    from modules.identity.infrastructure.token_revocations_repository import (
        PostgresTokenRevocationRepository as PersistentAccessBlacklist,
    )

    blacklist = PersistentAccessBlacklist()
    seen = _count_deletes(monkeypatch)

    for _ in range(5):
        blacklist.is_revoked("cualquiera")

    assert seen["delete"] == 1
