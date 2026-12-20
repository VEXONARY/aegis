"""Las claves de cifrado se validan al arrancar, no al primer uso."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from shared.infrastructure.config import get_settings


@pytest.fixture()
def valid_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused")
    return tmp_path / "sin-env"  # Ruta inexistente: no se carga ningún .env real.


def test_valid_fernet_keys_are_accepted(valid_env):
    settings = get_settings(valid_env)
    assert settings.encryption_key
    assert settings.backup_encryption_key


@pytest.mark.parametrize("name", ["ENCRYPTION_KEY", "BACKUP_ENCRYPTION_KEY"])
@pytest.mark.parametrize("bad_value", [
    "x6YQ2vFh0pL9sK3mN7bR1tW5zA8cE4gJ2u",  # base64url de 34 caracteres, no 32 bytes
    "no-es-una-clave",
])
def test_invalid_fernet_key_fails_at_startup(monkeypatch, valid_env, name, bad_value):
    monkeypatch.setenv(name, bad_value)
    with pytest.raises(RuntimeError) as error:
        get_settings(valid_env)
    message = str(error.value)
    assert name in message
    assert "Fernet.generate_key()" in message
    assert bad_value not in message  # Nunca se repite el secreto en el error.
