"""Pruebas del alta y recuperación local de administradores."""

from __future__ import annotations

import builtins

import pytest

import admin_cli
from shared.domain.errors import InvalidInput


def test_bootstrap_admin_creates_verified_admin_without_echoing_password(monkeypatch, capsys):
    calls = {}
    answers = iter(("admin-local", "admin@example.test"))

    class FakeHasher:
        def hash(self, password):
            calls["password"] = password
            return "hashed-password"

    class FakeUsers:
        def add(self, username, password_hash, role, email, phone, email_verified):
            calls["user"] = (username, password_hash, role, email, phone, email_verified)
            return 37

    monkeypatch.setattr(admin_cli.db, "fetch_one", lambda _sql: {"amount": 0})
    monkeypatch.setattr(builtins, "input", lambda _prompt: next(answers))
    monkeypatch.setattr(admin_cli.getpass, "getpass", lambda _prompt: "Strong-Passw0rd!")
    monkeypatch.setattr(admin_cli, "Pbkdf2PasswordHasher", FakeHasher)
    monkeypatch.setattr(admin_cli, "PostgresUserRepository", FakeUsers)

    admin_cli._bootstrap_admin()

    assert calls["user"] == (
        "admin-local", "hashed-password", "admin", "admin@example.test", None, True
    )
    assert "Strong-Passw0rd!" not in capsys.readouterr().out


def test_bootstrap_admin_refuses_when_instance_already_has_users(monkeypatch):
    monkeypatch.setattr(admin_cli.db, "fetch_one", lambda _sql: {"amount": 1})

    with pytest.raises(InvalidInput, match="Ya hay cuentas"):
        admin_cli._bootstrap_admin()


def test_reset_admin_updates_password_and_revokes_sessions(monkeypatch):
    calls = {}

    class FakeHasher:
        def hash(self, password):
            calls["password"] = password
            return "hashed-password"

    class FakeSessions:
        def revoke_user(self, user_id):
            calls["revoked_user_id"] = user_id

    monkeypatch.setattr(admin_cli.db, "fetch_one", lambda _sql, _params: {"id": 9, "rol": "admin"})
    monkeypatch.setattr(admin_cli.db, "execute", lambda sql, params: calls.update(sql=sql, params=params))
    monkeypatch.setattr(admin_cli, "PostgresRefreshSessionRepository", FakeSessions)
    monkeypatch.setattr(builtins, "input", lambda _prompt: "admin-local")
    monkeypatch.setattr(admin_cli.getpass, "getpass", lambda _prompt: "Strong-Passw0rd!")
    monkeypatch.setattr(admin_cli, "Pbkdf2PasswordHasher", FakeHasher)

    admin_cli._reset_admin()

    assert calls["params"] == ("hashed-password", 9)
    assert calls["password"] not in calls["params"]
    assert calls["revoked_user_id"] == 9
