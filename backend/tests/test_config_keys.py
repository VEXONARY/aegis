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


def test_required_secrets_can_be_loaded_from_files(monkeypatch, valid_env, tmp_path):
    encryption_key = Fernet.generate_key().decode()
    backup_key = Fernet.generate_key().decode()
    secret_values = {
        "ENCRYPTION_KEY": encryption_key,
        "BACKUP_ENCRYPTION_KEY": backup_key,
        "SESSION_SECRET": "local-session-test-secret",
        "DB_PASSWORD": "local-db-test-secret",
    }
    for name, value in secret_values.items():
        secret_file = tmp_path / name.lower()
        secret_file.write_text(value + "\n", encoding="utf-8")
        monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv(f"{name}_FILE", str(secret_file))

    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_NAME", "aegis")
    monkeypatch.setenv("DB_USER", "aegis")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    settings = get_settings(valid_env)
    assert settings.encryption_key == encryption_key
    assert settings.backup_encryption_key == backup_key
    assert settings.session_secret == secret_values["SESSION_SECRET"]
    assert "local-db-test-secret" in settings.database_url


def test_public_registration_defaults_to_disabled(monkeypatch, valid_env):
    monkeypatch.delenv("PUBLIC_REGISTRATION_ENABLED", raising=False)
    monkeypatch.delenv("MAINTENANCE_MODE", raising=False)

    settings = get_settings(valid_env)

    assert settings.public_registration_enabled is False
    assert settings.maintenance_mode is False


def test_instance_id_is_optional_and_read_from_environment(monkeypatch, valid_env):
    monkeypatch.delenv("INSTANCE_ID_FILE", raising=False)
    monkeypatch.setenv("INSTANCE_ID", "instance-test-001")
    assert get_settings(valid_env).instance_id == "instance-test-001"

    monkeypatch.delenv("INSTANCE_ID")
    assert get_settings(valid_env).instance_id is None


def test_instance_id_can_be_loaded_from_file(monkeypatch, valid_env, tmp_path):
    instance_file = tmp_path / "instance-id"
    instance_file.write_text("instance-test-002\n", encoding="utf-8")
    monkeypatch.delenv("INSTANCE_ID", raising=False)
    monkeypatch.setenv("INSTANCE_ID_FILE", str(instance_file))

    assert get_settings(valid_env).instance_id == "instance-test-002"
