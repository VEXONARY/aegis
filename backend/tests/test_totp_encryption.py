"""El secreto TOTP se guarda cifrado (auditoría 2026-12-16, hallazgo 5)."""

from __future__ import annotations

import pyotp
import pytest

from shared.infrastructure import crypto


def _raw(db, user_id):
    return db.fetch_one(
        "SELECT totp_secret, totp_pending_secret FROM app_users WHERE id = ?", (user_id,)
    )


@pytest.fixture()
def user(db):
    import helpers

    return helpers.create_app_user("ana2fa", "Contrasena-Segura-123", rol="admin", email="ana2fa@ejemplo.com")


def test_secreto_pendiente_y_activo_cifrados(db, user):
    import helpers

    secret = helpers.generate_totp_secret(user)["secret"]
    pending = _raw(db, user)["totp_pending_secret"]
    assert pending != secret
    assert secret not in pending
    assert crypto.decrypt(pending) == secret

    helpers.confirm_totp(user, pyotp.TOTP(secret).now())
    row = _raw(db, user)
    assert row["totp_pending_secret"] is None
    assert row["totp_secret"] != secret
    assert crypto.decrypt(row["totp_secret"]) == secret
    assert helpers.verify_totp_code(user, pyotp.TOTP(secret).now()) is True


def test_secretos_antiguos_en_claro_siguen_funcionando_y_se_cifran(db, user):
    import helpers

    legacy = pyotp.random_base32()
    pending = pyotp.random_base32()
    db.execute(
        "UPDATE app_users SET totp_secret = ?, totp_pending_secret = ?, totp_enabled = 1 WHERE id = ?",
        (legacy, pending, user),
    )
    assert helpers.verify_totp_code(user, pyotp.TOTP(legacy).now()) is True

    assert helpers.encrypt_legacy_totp_secrets() == 1
    row = _raw(db, user)
    assert crypto.decrypt(row["totp_secret"]) == legacy
    assert crypto.decrypt(row["totp_pending_secret"]) == pending
    assert helpers.verify_totp_code(user, pyotp.TOTP(legacy).now()) is True
    # Una segunda pasada no vuelve a cifrar lo ya cifrado.
    assert helpers.encrypt_legacy_totp_secrets() == 0
    assert crypto.decrypt(_raw(db, user)["totp_secret"]) == legacy


def test_secreto_que_no_se_puede_descifrar_no_rompe_el_login(db, user, monkeypatch):
    from cryptography.fernet import Fernet

    import shared.infrastructure.config as cfg
    import helpers

    secret = helpers.generate_totp_secret(user)["secret"]
    helpers.confirm_totp(user, pyotp.TOTP(secret).now())
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    cfg._settings = None
    assert helpers.verify_totp_code(user, pyotp.TOTP(secret).now()) is False
