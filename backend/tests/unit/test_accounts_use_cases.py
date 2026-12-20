"""Casos de uso de cuentas con repositorio y cifrado en memoria."""

from __future__ import annotations

import pytest

from modules.accounts.application.use_cases.create_account import CreateAccount
from modules.accounts.application.use_cases.delete_account import DeleteAccount
from modules.accounts.application.use_cases.get_account import GetAccount
from modules.accounts.application.use_cases.list_accounts import ListAccounts
from modules.accounts.application.use_cases.update_account import UpdateAccount
from modules.audit.application.use_cases.log_action import LogAction
from modules.accounts.domain.entities import AccountRecord
from shared.domain.errors import InvalidInput, NotFound


class FakePatCipher:
    def seal(self, pat):
        return "sealed:" + pat

    def unseal(self, sealed):
        return sealed.removeprefix("sealed:")


class FakeAccountRepository:
    def __init__(self):
        self.rows: dict[int, AccountRecord] = {}
        self.projects: dict[int, int] = {}

    def add(self, nombre, provider, pat_sealed, owner_user_id):
        new_id = len(self.rows) + 1
        self.rows[new_id] = AccountRecord(new_id, nombre, provider, owner_user_id, True,
                                          "2026-12-19", pat_sealed)
        return new_id

    def get(self, account_id, owner_user_id=None):
        row = self.rows.get(account_id)
        if row is None or (owner_user_id is not None and row.owner_user_id != owner_user_id):
            return None
        return row

    def list(self, owner_user_id=None):
        return [r for r in self.rows.values()
                if owner_user_id is None or r.owner_user_id == owner_user_id]

    def list_active(self, owner_user_id):
        return [r for r in self.list(owner_user_id) if r.activo]

    def find_group(self, provider, nombre, owner_user_id):
        for r in self.list_active(owner_user_id):
            if r.provider == provider and r.nombre == nombre:
                return r.id
        return None

    def find_default_group(self, owner_user_id):
        return None

    def rename(self, account_id, nombre, provider):
        old = self.rows[account_id]
        self.rows[account_id] = AccountRecord(old.id, nombre, provider, old.owner_user_id,
                                              old.activo, old.created_at, old.pat_sealed)

    def update(self, account_id, nombre, provider, pat_sealed, owner_user_id):
        old = self.rows[account_id]
        self.rows[account_id] = AccountRecord(old.id, nombre, provider, old.owner_user_id,
                                              old.activo, old.created_at, pat_sealed)

    def count_projects(self, account_id, owner_user_id):
        return self.projects.get(account_id, 0)

    def delete(self, account_id, owner_user_id):
        self.rows.pop(account_id, None)

    def get_sealed_pat(self, account_id):
        row = self.rows.get(account_id)
        return None if row is None else (row.pat_sealed or "")


class FakeAuditRepository:
    def __init__(self):
        self.entries = []

    def add(self, accion, resultado, app_user_id, project_id, detalle):
        self.entries.append((accion, resultado, app_user_id, project_id, detalle))


@pytest.fixture
def parts():
    repo, audit = FakeAccountRepository(), FakeAuditRepository()
    return repo, FakePatCipher(), audit, LogAction(audit)


def test_crear_cuenta_cifra_pat_y_audita(parts):
    repo, cipher, audit, log = parts
    account_id = CreateAccount(repo, cipher, log).execute(
        " Mi cuenta ", " sbp_secreto ", provider="supabase", owner_user_id=7)

    assert repo.rows[account_id].pat_sealed == "sealed:sbp_secreto"
    assert repo.rows[account_id].nombre == "Mi cuenta"
    assert audit.entries == [
        ("app_cuenta_crear", "ok", 7, None, "cuenta 'Mi cuenta' (supabase)")]


def test_crear_cuenta_con_mismo_pat_reutiliza_la_existente(parts):
    repo, cipher, audit, log = parts
    crear = CreateAccount(repo, cipher, log)
    primero = crear.execute("A", "sbp_x", owner_user_id=1)
    segundo = crear.execute("Renombrada", "sbp_x", owner_user_id=1)

    assert primero == segundo
    assert repo.rows[primero].nombre == "Renombrada"
    assert len(repo.rows) == 1


def test_crear_cuenta_supabase_sin_pat_es_invalida(parts):
    repo, cipher, audit, log = parts
    with pytest.raises(InvalidInput):
        CreateAccount(repo, cipher, log).execute("A", "", owner_user_id=1)
    assert audit.entries == []


def test_crear_cuenta_sin_auditoria_no_escribe_entradas(parts):
    repo, cipher, audit, log = parts
    CreateAccount(repo, cipher, log).execute("A", "sbp_x", owner_user_id=1, audit=False)
    assert audit.entries == []


def test_obtener_cuenta_ajena_da_not_found_y_oculta_el_pat(parts):
    repo, cipher, audit, log = parts
    account_id = CreateAccount(repo, cipher, log).execute("A", "sbp_abcd1234", owner_user_id=1)

    with pytest.raises(NotFound, match="Cuenta no encontrada."):
        GetAccount(repo, cipher).execute(account_id, owner_user_id=2)
    cuenta = GetAccount(repo, cipher).execute(account_id, owner_user_id=1)
    assert cuenta.has_pat is True
    assert cuenta.pat_masked == "••••1234"
    assert "sbp_abcd1234" not in repr(cuenta)


def test_listar_cuentas_filtra_por_propietario(parts):
    repo, cipher, audit, log = parts
    crear = CreateAccount(repo, cipher, log)
    crear.execute("A", "sbp_a", owner_user_id=1)
    crear.execute("B", "sbp_b", owner_user_id=2)

    assert [c.nombre for c in ListAccounts(repo, cipher).execute(owner_user_id=1)] == ["A"]


def test_editar_cuenta_conserva_pat_y_audita(parts):
    repo, cipher, audit, log = parts
    account_id = CreateAccount(repo, cipher, log).execute("A", "sbp_x", owner_user_id=1)
    UpdateAccount(repo, cipher, log).execute(account_id, nombre="Nueva", owner_user_id=1)

    assert repo.rows[account_id].nombre == "Nueva"
    assert repo.rows[account_id].pat_sealed == "sealed:sbp_x"
    assert audit.entries[-1] == ("app_cuenta_editar", "ok", 1, None, f"cuenta id {account_id}")


def test_editar_cuenta_inexistente_da_error_de_entrada(parts):
    repo, cipher, audit, log = parts
    with pytest.raises(InvalidInput, match="La cuenta no existe."):
        UpdateAccount(repo, cipher, log).execute(99, nombre="X", owner_user_id=1)


def test_eliminar_cuenta_con_proyectos_falla_y_sin_proyectos_audita(parts):
    repo, cipher, audit, log = parts
    account_id = CreateAccount(repo, cipher, log).execute("A", "sbp_x", owner_user_id=1)
    repo.projects[account_id] = 2
    borrar = DeleteAccount(repo, log)

    with pytest.raises(InvalidInput):
        borrar.execute(account_id, owner_user_id=1)
    assert account_id in repo.rows
    repo.projects[account_id] = 0
    borrar.execute(account_id, owner_user_id=1)
    assert account_id not in repo.rows
    assert audit.entries[-1] == ("app_cuenta_eliminar", "ok", 1, None, f"cuenta id {account_id}")
    with pytest.raises(NotFound):
        borrar.execute(account_id, owner_user_id=1)
