"""La conexión a la base de la app se arma con DB_HOST, DB_PORT, DB_NAME, etc."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from psycopg.conninfo import conninfo_to_dict

from shared.infrastructure.config import get_settings

DB_VARS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_SSLMODE", "DATABASE_URL")


@pytest.fixture()
def base_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("SESSION_SECRET", "test-session-secret")
    for name in DB_VARS:
        monkeypatch.delenv(name, raising=False)
    return tmp_path / "sin-env"  # Ruta inexistente: no se carga ningún .env real.


def _use_db_vars(monkeypatch, **overrides):
    values = {
        "DB_HOST": "db.example.com",
        "DB_PORT": "6432",
        "DB_NAME": "aegis",
        "DB_USER": "aegis_app",
        "DB_PASSWORD": "clave con espacios y 'comillas'",
        "DB_SSLMODE": "verify-full",
    }
    values.update(overrides)
    for name, value in values.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


def test_la_conexion_se_arma_con_las_variables_db(monkeypatch, base_env):
    _use_db_vars(monkeypatch)
    params = conninfo_to_dict(get_settings(base_env).database_url)
    assert params == {
        "host": "db.example.com",
        "port": "6432",
        "dbname": "aegis",
        "user": "aegis_app",
        "password": "clave con espacios y 'comillas'",
        "sslmode": "verify-full",
    }


def test_puerto_y_sslmode_tienen_valores_por_defecto(monkeypatch, base_env):
    _use_db_vars(monkeypatch, DB_PORT=None, DB_SSLMODE=None)
    params = conninfo_to_dict(get_settings(base_env).database_url)
    assert params["port"] == "5432"
    assert params["sslmode"] == "require"


def test_las_variables_db_tienen_prioridad_sobre_database_url(monkeypatch, base_env):
    _use_db_vars(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://viejo:viejo@supabase.example.com/postgres")
    assert conninfo_to_dict(get_settings(base_env).database_url)["host"] == "db.example.com"


def test_database_url_sigue_funcionando_sin_variables_db(monkeypatch, base_env):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:5432/aegis")
    assert conninfo_to_dict(get_settings(base_env).database_url)["host"] == "127.0.0.1"


@pytest.mark.parametrize("missing", ["DB_NAME", "DB_USER", "DB_PASSWORD"])
def test_falta_una_variable_db_obligatoria(monkeypatch, base_env, missing):
    _use_db_vars(monkeypatch, **{missing: None})
    with pytest.raises(RuntimeError) as error:
        get_settings(base_env)
    assert missing in str(error.value)
    assert "clave con espacios" not in str(error.value)  # Nunca se repite la contraseña.


def test_sin_ninguna_configuracion_de_base_falla(base_env):
    with pytest.raises(RuntimeError) as error:
        get_settings(base_env)
    assert "DB_HOST" in str(error.value)


def test_puerto_invalido_falla(monkeypatch, base_env):
    _use_db_vars(monkeypatch, DB_PORT="cinco")
    with pytest.raises(RuntimeError) as error:
        get_settings(base_env)
    assert "DB_PORT" in str(error.value)


def test_las_pruebas_nunca_usan_las_variables_db_de_un_env_real(tmp_path):
    """Un .env con DB_HOST (la base real) no debe desviar las pruebas, que borran schemas."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DB_HOST=base-real.example.com\nDB_NAME=produccion\nDB_USER=u\nDB_PASSWORD=p\n",
        encoding="utf-8",
    )
    params = conninfo_to_dict(get_settings(env_file).database_url)
    assert params.get("host") != "base-real.example.com"


def test_el_env_y_los_datos_se_buscan_en_backend():
    """`.env` y `data/` cuelgan de backend/, aunque config.py viva en shared/."""
    from pathlib import Path

    from shared.infrastructure import config

    backend = Path(__file__).resolve().parent.parent
    assert config.PROJECT_ROOT == backend
    assert config.DEFAULT_ENV_FILE == backend / ".env"
