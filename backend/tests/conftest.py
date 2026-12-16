"""Fixtures PostgreSQL aisladas en una base de datos de pruebas dedicada."""

from __future__ import annotations

import os

# Permite importar la aplicación en tests sin abrir una conexión. Los tests que
# acceden a datos requieren TEST_DATABASE_URL con una base dedicada cuyo nombre
# incluya "test"; cada fixture limpia solo los schemas/tablas de Aegis.
os.environ.setdefault(
    "DATABASE_URL",
    os.environ.get("TEST_DATABASE_URL", "postgresql://unused:unused@127.0.0.1/unused"),
)
# Las pruebas borran schemas: nunca deben tomar DB_HOST, DB_NAME, etc. del .env real.
# Una variable ya definida (aunque esté vacía) no la sobrescribe load_dotenv, y
# sin DB_HOST la configuración usa DATABASE_URL, que aquí es la base de pruebas.
for _name in ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_SSLMODE"):
    os.environ[_name] = ""
# Brevo nunca debe enviar correos reales en las pruebas: aunque el .env real
# tenga una clave, aquí se fuerza una ficticia y una URL local sin servicio
# (puerto 9, «discard»). Las pruebas sustituyen el envío con `sent_emails`.
os.environ["BREVO_API_KEY"] = "xkeysib-pruebas-sin-envio"
os.environ["BREVO_API_URL"] = "http://127.0.0.1:9/v3"
os.environ["EMAIL_SENDER_ADDRESS"] = "avisos@aegis.test"
os.environ["EMAIL_SENDER_NAME"] = "Aegis"
os.environ["EMAIL_CODE_TTL_MINUTES"] = "10"
# Claves Fernet válidas solo para pruebas; la configuración rechaza claves mal formadas.
os.environ.setdefault("ENCRYPTION_KEY", "9oC_BVRVJCDj5A8qLVBo1Js8eKufqyhJILJ45WTPh80=")
os.environ.setdefault("BACKUP_ENCRYPTION_KEY", "W65nHbHG_ehE6i-N-ZO2yQzeMWSO-b-ECCblA_T5F-0=")
os.environ.setdefault("SESSION_SECRET", "test-session-secret")

import pytest  # noqa: E402


def pytest_collection_modifyitems(items):
    """Marca automáticamente pruebas que necesitan PostgreSQL persistente."""
    for item in items:
        if "db" in item.fixturenames:
            item.add_marker(pytest.mark.database)


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    from api.rate_limit import limiter
    from api.throttle import throttle

    yield
    try:
        limiter._storage.reset()
    except Exception:  # noqa: BLE001
        pass
    # El mini-WAF por IP guarda estado en memoria: todas las pruebas usan la misma IP.
    throttle._hits.clear()
    throttle._blocked_until.clear()


@pytest.fixture()
def db(monkeypatch):
    """Inicializa los schemas en TEST_DATABASE_URL, que debe ser desechable."""
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("Define TEST_DATABASE_URL para ejecutar pruebas con PostgreSQL")

    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict
    from cryptography.fernet import Fernet

    db_name = conninfo_to_dict(test_url).get("dbname", "")
    if "test" not in db_name.lower():
        pytest.fail("TEST_DATABASE_URL debe apuntar a una base dedicada cuyo nombre incluya 'test'.")

    schemas = ("identity", "integrations", "app", "backups", "audit")
    legacy_tables = (
        "backup_jobs", "backup_history", "audit_log", "projects", "accounts",
        "refresh_sessions", "access_token_revocations", "app_users", "web_users",
        "permissions", "users", "schema_migrations",
    )
    with psycopg.connect(test_url, autocommit=True) as admin_conn:
        for schema in schemas:
            admin_conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        names = sql.SQL(", ").join(sql.Identifier("public", table) for table in legacy_tables)
        admin_conn.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(names))

    monkeypatch.setenv("DATABASE_URL", test_url)
    monkeypatch.setenv("BACKUP_DIR", "/tmp/aegis-test-backups")
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", Fernet.generate_key().decode())

    import core.config as cfg
    from core import db as db_mod

    cfg._settings = None
    db_mod.init_db()
    yield db_mod
    cfg._settings = None


@pytest.fixture()
def sent_emails(monkeypatch):
    """Simula Brevo: guarda cada correo en una lista en lugar de enviarlo."""
    from services import email_brevo

    outbox: list[dict] = []

    def fake_deliver(to_email, to_name, subject, html, text):
        outbox.append({"to": to_email, "name": to_name, "subject": subject,
                       "html": html, "text": text})

    monkeypatch.setattr(email_brevo, "deliver", fake_deliver)
    return outbox
