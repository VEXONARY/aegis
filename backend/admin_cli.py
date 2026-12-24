"""Alta inicial y recuperación local de administradores.

Se ejecuta dentro del contenedor con `docker compose run`; nunca expone una
ruta HTTP para crear o restablecer administradores.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from modules.identity.domain.rules import validate_new_password, validate_registration
from modules.identity.infrastructure.passwords import Pbkdf2PasswordHasher
from modules.identity.infrastructure.refresh_sessions_repository import PostgresRefreshSessionRepository
from modules.identity.infrastructure.users_repository import PostgresUserRepository
from shared.domain.errors import InvalidInput
from shared.infrastructure import database as db
from shared.infrastructure.config import settings


def _confirmed_password() -> str:
    password = getpass.getpass("Contraseña nueva: ")
    confirmation = getpass.getpass("Confirma la contraseña: ")
    if password != confirmation:
        raise InvalidInput("Las contraseñas no coinciden.")
    validate_new_password(password)
    return password


def _bootstrap_admin() -> None:
    existing = db.fetch_one("SELECT count(*) AS amount FROM app_users")
    if int(existing["amount"]) != 0:
        raise InvalidInput("Ya hay cuentas en esta instancia. No se creó otro administrador.")

    username = input("Nombre de usuario administrador: ").strip()
    email = input("Correo del administrador: ").strip().lower()
    password = _confirmed_password()
    username, email, _ = validate_registration(username, email, password, None)
    user_id = PostgresUserRepository().add(
        username,
        Pbkdf2PasswordHasher().hash(password),
        "admin",
        email,
        None,
        True,
    )
    print(f"Administrador local creado (id {user_id}).")


def _reset_admin() -> None:
    username = input("Usuario administrador existente: ").strip()
    user = db.fetch_one(
        "SELECT id, rol FROM app_users WHERE lower(username) = lower(?)",
        (username,),
    )
    if user is None or user["rol"] != "admin":
        raise InvalidInput("No se encontró una cuenta administradora con ese usuario.")

    password = _confirmed_password()
    db.execute(
        "UPDATE app_users SET password_hash = ?, email_verified = 1, failed_attempts = 0, locked_until = NULL WHERE id = ?",
        (Pbkdf2PasswordHasher().hash(password), user["id"]),
    )
    PostgresRefreshSessionRepository().revoke_user(user["id"])
    print("Contraseña del administrador actualizada y sesiones renovables revocadas.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Administración local de cuentas Aegis")
    parser.add_argument("action", choices=("bootstrap", "reset-admin"))
    args = parser.parse_args()
    try:
        settings()
        db.init_db()
        if args.action == "bootstrap":
            _bootstrap_admin()
        else:
            _reset_admin()
        return 0
    except (InvalidInput, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        db.close_pool()


if __name__ == "__main__":
    raise SystemExit(main())
