"""Conexiones a bases de usuarios: sin inyección de parámetros ni acceso a redes internas.

Hallazgos 3 y 4 de la auditoría del 2026-12-16.
"""

from __future__ import annotations

import socket

import pytest
from fastapi.testclient import TestClient

from modules.projects.infrastructure.providers import postgres
from shared.infrastructure.postgres_client import connection as pg_client

PUBLIC_IP = "34.120.10.20"


def _fake_resolver(mapping):
    """getaddrinfo simulado: nombre -> lista de IP."""
    def resolve(host, port, *args, **kwargs):
        if host not in mapping:
            raise socket.gaierror("no existe")
        family = lambda ip: socket.AF_INET6 if ":" in ip else socket.AF_INET  # noqa: E731
        return [(family(ip), socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]
    return resolve


@pytest.fixture()
def resolver(monkeypatch):
    mapping = {"db.ejemplo.com": [PUBLIC_IP]}
    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver(mapping))
    return mapping


# --------------------------------------------------------------------------
# Hallazgo 3: parámetros de conexión inyectados
# --------------------------------------------------------------------------

@pytest.mark.parametrize("dbname", [
    "dbname=postgres host=10.0.0.5",
    "postgres sslmode=disable passfile=/etc/passwd",
    "postgresql://otro/postgres",
    "base\nmala",
])
def test_nombre_de_base_con_parametros_se_rechaza(dbname):
    with pytest.raises(ValueError):
        pg_client.build_dsn(host="db.ejemplo.com", dbname=dbname, username="u", password="p")


def test_uri_con_parametros_codificados_se_rechaza():
    with pytest.raises(ValueError):
        pg_client.parse_dsn("postgresql://u:p@db.ejemplo.com:5432/dbname%3Dx%20host%3D10.0.0.5")


@pytest.mark.parametrize("host", ["/var/run/postgresql", "a.com,b.com", "db ejemplo.com", "host=x"])
def test_host_no_valido_se_rechaza(host):
    with pytest.raises(ValueError):
        pg_client.build_dsn(host=host, dbname="postgres")


@pytest.mark.parametrize("user", ["u=x", "usuario\x00", "a\nb"])
def test_usuario_no_valido_se_rechaza(user):
    with pytest.raises(ValueError):
        pg_client.build_dsn(host="db.ejemplo.com", dbname="postgres", username=user, password="p")


def test_sslmode_desconocido_se_rechaza():
    with pytest.raises(ValueError):
        pg_client.build_dsn(host="db.ejemplo.com", dbname="postgres", sslmode="disable host=x")


@pytest.mark.parametrize("dbname,user,host", [
    ("postgres", "postgres.abcdefghij", "aws-0-us-east-1.pooler.supabase.com"),
    ("mi_base-2026", "app.user", "10.0.0.5"),
    ("Ventas 2026", "ana@empresa", "[2001:db8::1]"),
])
def test_valores_normales_se_aceptan(dbname, user, host):
    dsn = pg_client.build_dsn(host=host, dbname=dbname, username=user, password="p=s s", sslmode="require")
    data = pg_client.parse_dsn(dsn)
    assert data["dbname"] == dbname
    assert data["user"] == user
    assert data["password"] == "p=s s"


def test_pg_dump_no_acepta_cadenas_que_no_son_uri(tmp_path):
    from modules.backups.infrastructure import runner

    with pytest.raises(ValueError):
        runner._dump_command("host=10.0.0.5 dbname=postgres", tmp_path / "x.dump", None)


def test_pg_dump_rechaza_nombre_de_base_inyectado(tmp_path, resolver):
    from modules.backups.infrastructure import runner

    bad = "postgresql://u:p@db.ejemplo.com:5432/dbname%3Dx%20host%3D10.0.0.5"
    with pytest.raises(ValueError):
        runner._dump_command(bad, tmp_path / "x.dump", None)


# --------------------------------------------------------------------------
# Hallazgo 4: redes internas
# --------------------------------------------------------------------------

@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.1.2.3", "172.18.0.1", "192.168.0.101", "100.101.102.103",
    "169.254.169.254", "0.0.0.0", "::1", "::ffff:127.0.0.1", "fd00::1", "fe80::1",
])
def test_redes_internas_bloqueadas(monkeypatch, ip):
    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"interno.ejemplo.com": [ip]}))
    with pytest.raises(pg_client.ConnectionTargetError) as error:
        pg_client.resolve_destination("interno.ejemplo.com", 5432)
    assert "privad" in str(error.value)


def test_nombre_que_resuelve_a_una_ip_interna_tambien_se_bloquea(monkeypatch):
    monkeypatch.setattr(pg_client, "_getaddrinfo",
                        _fake_resolver({"mixto.ejemplo.com": [PUBLIC_IP, "10.0.0.7"]}))
    with pytest.raises(pg_client.ConnectionTargetError):
        pg_client.resolve_destination("mixto.ejemplo.com", 5432)


def test_ip_publica_permitida(resolver):
    assert pg_client.resolve_destination("db.ejemplo.com", 5432) == PUBLIC_IP


def test_host_que_no_existe(resolver):
    with pytest.raises(pg_client.ConnectionTargetError) as error:
        pg_client.resolve_destination("no-existe.ejemplo.com", 5432)
    assert "No encontramos ese servidor" in str(error.value)


def test_redes_autorizadas_en_la_configuracion(monkeypatch):
    import shared.infrastructure.config as cfg

    monkeypatch.setenv("CONNECTION_ALLOWED_NETWORKS", "10.0.0.0/8, 100.64.0.0/10")
    cfg._settings = None
    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"nas.local": ["10.1.2.3"], "vps": ["100.80.1.2"], "otro": ["192.168.1.5"]}))
    try:
        assert pg_client.resolve_destination("nas.local", 5432) == "10.1.2.3"
        assert pg_client.resolve_destination("vps", 5432) == "100.80.1.2"
        with pytest.raises(pg_client.ConnectionTargetError):
            pg_client.resolve_destination("otro", 5432)
    finally:
        cfg._settings = None


def test_redes_internas_autorizadas_restringen_puertos(monkeypatch):
    import shared.infrastructure.config as cfg

    monkeypatch.setenv("CONNECTION_ALLOWED_NETWORKS", "10.0.0.0/8")
    monkeypatch.setenv("CONNECTION_ALLOWED_PORTS", "5432,6432")
    cfg._settings = None
    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"nas.local": ["10.1.2.3"]}))
    try:
        assert pg_client.resolve_destination("nas.local", 5432) == "10.1.2.3"
        assert pg_client.resolve_destination("nas.local", 6432) == "10.1.2.3"
        with pytest.raises(pg_client.ConnectionTargetError) as error:
            pg_client.resolve_destination("nas.local", 5433)
        assert "CONNECTION_ALLOWED_PORTS" in str(error.value)
    finally:
        cfg._settings = None


def test_configuracion_de_redes_invalida_falla_al_arrancar(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet

    from shared.infrastructure.config import get_settings

    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused")
    monkeypatch.setenv("CONNECTION_ALLOWED_NETWORKS", "10.0.0.0/8,no-es-una-red")
    with pytest.raises(RuntimeError) as error:
        get_settings(tmp_path / "sin-env")
    assert "CONNECTION_ALLOWED_NETWORKS" in str(error.value)


def test_configuracion_de_puertos_invalida_falla_al_arrancar(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet

    from shared.infrastructure.config import get_settings

    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused")
    monkeypatch.setenv("CONNECTION_ALLOWED_PORTS", "5432,no-es-un-puerto")
    with pytest.raises(RuntimeError) as error:
        get_settings(tmp_path / "sin-env")
    assert "CONNECTION_ALLOWED_PORTS" in str(error.value)


def test_psql_se_conecta_a_la_ip_comprobada(resolver):
    """PGHOSTADDR fija la IP revisada: un cambio de DNS entre la comprobación
    y la conexión no lleva a otra máquina."""
    env = pg_client.psql_env("postgresql://u:p@db.ejemplo.com:5432/postgres")
    assert env["PGHOSTADDR"] == PUBLIC_IP


def test_prueba_de_conexion_bloqueada_no_lanza_psql(monkeypatch):
    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"localhost": ["127.0.0.1"]}))
    monkeypatch.setattr(postgres.shutil, "which", lambda name: "/usr/bin/psql")
    monkeypatch.setattr(postgres.subprocess, "run",
                        lambda *a, **k: pytest.fail("no debe ejecutar psql"))
    result = postgres.test_connection("postgresql://postgres:x@localhost:5432/postgres")
    assert result.ok is False
    assert result.checked is True
    assert "privad" in result.detalle


def test_pg_dump_bloquea_redes_internas(monkeypatch, tmp_path):
    from modules.backups.infrastructure import runner

    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"interno": ["10.0.0.9"]}))
    with pytest.raises(pg_client.ConnectionTargetError):
        runner._dump_command("postgresql://u:p@interno:5432/postgres", tmp_path / "x.dump", None)


def test_backup_hacia_red_interna_falla_con_mensaje_claro(monkeypatch, tmp_path):
    from modules.backups.infrastructure import runner

    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"interno": ["10.0.0.9"]}))
    monkeypatch.setattr(runner, "backup_path_for", lambda slug: (tmp_path, tmp_path / f"{slug}.dump"))
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: pytest.fail("no debe lanzar pg_dump"))
    result = runner.run_backup({"id": 999, "slug": "interna",
                                "connection_plain": "postgresql://u:p@interno:5432/postgres"})
    assert result.ok is False
    assert "privad" in result.detalle


# --------------------------------------------------------------------------
# API: prueba de conexión
# --------------------------------------------------------------------------

def _headers(client):
    from helpers import create_app_user

    create_app_user("admin", "AdminPass-12345", rol="admin", email="admin@ejemplo.com")
    token = client.post("/api/auth/login", json={"email": "admin@ejemplo.com", "password": "AdminPass-12345"}).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


def _fields(host="localhost"):
    return {"provider": "postgres", "connection_fields": {
        "host": host, "port": 5432, "maintenance_db": "postgres",
        "username": "postgres", "password": "x"}}


def test_api_prueba_de_conexion_a_localhost_se_bloquea(db, monkeypatch):
    from shared.presentation.app import create_app

    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"localhost": ["127.0.0.1"]}))
    monkeypatch.setattr(postgres.shutil, "which", lambda name: "/usr/bin/psql")
    monkeypatch.setattr(postgres.subprocess, "run", lambda *a, **k: pytest.fail("no debe ejecutar psql"))
    with TestClient(create_app()) as client:
        r = client.post("/api/projects/test-connection", json=_fields(), headers=_headers(client))
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "privad" in r.json()["detalle"]


def test_api_nombre_de_base_inyectado_responde_400(db):
    from shared.presentation.app import create_app

    body = _fields("db.ejemplo.com")
    body["connection_fields"]["maintenance_db"] = "dbname=postgres host=10.0.0.5"
    with TestClient(create_app()) as client:
        r = client.post("/api/projects/test-connection", json=body, headers=_headers(client))
    assert r.status_code == 400


def test_api_prueba_de_conexion_tiene_limite_por_usuario(db, monkeypatch):
    from shared.presentation.app import create_app
    from modules.projects.infrastructure.providers import connection_limits

    monkeypatch.setattr(pg_client, "_getaddrinfo", _fake_resolver({"localhost": ["127.0.0.1"]}))
    with TestClient(create_app()) as client:
        headers = _headers(client)
        codes = [client.post("/api/projects/test-connection", json=_fields(), headers=headers).status_code
                 for _ in range(connection_limits.MAX_TESTS_PER_MINUTE + 1)]
    assert codes[:-1] == [200] * connection_limits.MAX_TESTS_PER_MINUTE
    assert codes[-1] == 429
