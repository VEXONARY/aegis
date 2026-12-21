"""La configuración de Brevo se valida al arrancar y nunca repite la clave."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from shared.infrastructure.config import get_settings

KEY = "xkeysib-0123456789abcdef-PRUEBA"


@pytest.fixture()
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused")
    for name in ("BREVO_API_KEY", "BREVO_API_URL", "EMAIL_SENDER_ADDRESS",
                 "EMAIL_SENDER_NAME", "EMAIL_CODE_TTL_MINUTES"):
        monkeypatch.setenv(name, "")
    return tmp_path / "sin-env"


def test_sin_clave_el_envio_queda_desactivado(env):
    settings = get_settings(env)
    assert settings.email_enabled is False
    assert settings.brevo_api_url == "https://api.brevo.com/v3"
    assert settings.email_code_ttl_minutes == 10


def test_configuracion_completa(monkeypatch, env):
    monkeypatch.setenv("BREVO_API_KEY", KEY)
    monkeypatch.setenv("EMAIL_SENDER_ADDRESS", "Avisos@Ejemplo.com")
    monkeypatch.setenv("EMAIL_SENDER_NAME", "Aegis")
    settings = get_settings(env)
    assert settings.email_enabled is True
    assert settings.email_sender_address == "avisos@ejemplo.com"
    assert settings.email_sender_name == "Aegis"


@pytest.mark.parametrize("sender", ["", "no-es-correo", "a@b"])
def test_clave_sin_remitente_valido_falla(monkeypatch, env, sender):
    monkeypatch.setenv("BREVO_API_KEY", KEY)
    monkeypatch.setenv("EMAIL_SENDER_ADDRESS", sender)
    with pytest.raises(RuntimeError) as error:
        get_settings(env)
    assert "EMAIL_SENDER_ADDRESS" in str(error.value)
    assert KEY not in str(error.value)


def test_clave_con_formato_incorrecto_falla_sin_repetirla(monkeypatch, env):
    bad = "xsmtpsib-clave-smtp-no-sirve"
    monkeypatch.setenv("BREVO_API_KEY", bad)
    monkeypatch.setenv("EMAIL_SENDER_ADDRESS", "avisos@ejemplo.com")
    with pytest.raises(RuntimeError) as error:
        get_settings(env)
    assert "BREVO_API_KEY" in str(error.value)
    assert bad not in str(error.value)


@pytest.mark.parametrize("url", ["http://api.brevo.com/v3", "ftp://x/v3", "no-url"])
def test_url_de_api_debe_ser_https(monkeypatch, env, url):
    monkeypatch.setenv("BREVO_API_URL", url)
    with pytest.raises(RuntimeError) as error:
        get_settings(env)
    assert "BREVO_API_URL" in str(error.value)


def test_url_local_sin_https_se_permite_para_simular(monkeypatch, env):
    monkeypatch.setenv("BREVO_API_URL", "http://127.0.0.1:9999/v3/")
    assert get_settings(env).brevo_api_url == "http://127.0.0.1:9999/v3"


@pytest.mark.parametrize("value,expected", [("1", 5), ("15", 15), ("500", 60), ("x", 10)])
def test_caducidad_del_codigo_acotada(monkeypatch, env, value, expected):
    monkeypatch.setenv("EMAIL_CODE_TTL_MINUTES", value)
    assert get_settings(env).email_code_ttl_minutes == expected
