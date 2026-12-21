"""La IP del cliente no se puede falsificar con X-Forwarded-For.

Solo un proxy de confianza (FORWARDED_ALLOW_IPS) puede indicar la IP real;
la app usa siempre `request.client.host`, que el middleware de proxy ya
corrige cuando el que conecta es ese proxy.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


class _FakeClient:
    def __init__(self, host):
        self.host = host


class _FakeRequest:
    def __init__(self, headers, host=None):
        self.headers = headers
        self.client = _FakeClient(host) if host else None


def test_client_address_ignora_x_forwarded_for():
    from shared.presentation.rate_limit import client_address

    request = _FakeRequest({"X-Forwarded-For": "1.2.3.4, 5.6.7.8"}, host="203.0.113.9")
    assert client_address(request) == "203.0.113.9"
    assert client_address(_FakeRequest({"X-Forwarded-For": "1.2.3.4"})) == "unknown"


@pytest.fixture()
def env(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet

    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused")
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    return tmp_path / "sin-env"


def test_por_defecto_solo_se_confia_en_localhost(env):
    from shared.infrastructure.config import get_settings

    assert get_settings(env).forwarded_allow_ips == "127.0.0.1"


def test_confiar_en_cualquier_origen_se_rechaza(monkeypatch, env):
    from shared.infrastructure.config import get_settings

    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "127.0.0.1,*")
    with pytest.raises(RuntimeError) as error:
        get_settings(env)
    assert "FORWARDED_ALLOW_IPS" in str(error.value)


def _login(client, xff):
    return client.post(
        "/api/auth/login",
        json={"email": "nadie@ejemplo.com", "password": "Clave-Incorrecta-1"},
        headers={"X-Forwarded-For": xff},
    )


def test_cambiar_x_forwarded_for_no_salta_el_limite_de_login(db):
    """Un cliente que no es el proxy no puede inventarse una IP por petición."""
    from shared.presentation.app import create_app

    with TestClient(create_app()) as client:
        codes = [_login(client, f"198.51.100.{i}").status_code for i in range(6)]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


def test_un_proxy_de_confianza_si_indica_la_ip_real(db, monkeypatch):
    """Detrás de un proxy de confianza, cada cliente real tiene su propio límite."""
    import shared.infrastructure.config as cfg
    from shared.presentation.app import create_app

    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "testclient")
    cfg._settings = None
    with TestClient(create_app()) as client:
        codes = [_login(client, f"198.51.100.{i}").status_code for i in range(6)]
    assert codes == [401] * 6
