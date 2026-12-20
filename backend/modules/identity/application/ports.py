"""Puertos del módulo identity."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from modules.identity.domain.entities import AppUser, Session


class Clock(Protocol):
    def now(self) -> float:
        """Segundos desde la época (como `time.time()`)."""
        ...


class UserRepository(Protocol):
    def get_by_id(self, user_id: int) -> AppUser | None: ...

    def get_by_username(self, username: str) -> AppUser | None:
        """Coincidencia exacta del nombre."""
        ...

    def find_by_email(self, email: str) -> AppUser | None:
        """Sin distinguir mayúsculas."""
        ...

    def list_all(self) -> list[AppUser]: ...

    def add(
        self,
        username: str,
        password_hash: str,
        rol: str,
        email: str | None,
        phone: str | None,
        email_verified: bool,
    ) -> int:
        """Lanza Conflict si el usuario o el correo ya existen."""
        ...

    def update(
        self,
        user_id: int,
        username: str,
        rol: str,
        activo: int,
        password_hash: str | None,
    ) -> None:
        """Con `password_hash` None, la contraseña no cambia."""
        ...

    def delete(self, user_id: int) -> None: ...

    def delete_unverified(self, user_id: int) -> None:
        """Deshace un alta cuyo correo aún no se confirmó."""
        ...

    def count(self) -> int: ...

    def count_active_admins(self) -> int: ...

    def username_taken(self, username: str) -> bool:
        """Sin distinguir mayúsculas."""
        ...

    def username_used_by_other(self, username: str, user_id: int) -> bool: ...

    def set_password_hash(self, user_id: int, password_hash: str) -> None: ...

    def set_totp_pending(self, user_id: int, sealed_secret: str) -> None: ...

    def enable_totp(self, user_id: int, sealed_secret: str) -> None:
        """Pasa el secreto pendiente a activo."""
        ...

    def disable_totp(self, user_id: int) -> None: ...

    def stored_totp_secrets(self) -> list[tuple[int, str | None, str | None]]:
        """(id, totp_secret, totp_pending_secret) de las cuentas con alguno."""
        ...

    def update_totp_secrets(self, user_id: int, updates: dict[str, str]) -> None:
        """`updates` solo admite `totp_secret` y `totp_pending_secret`."""
        ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, stored: str) -> bool: ...

    def needs_rehash(self, stored: str) -> bool: ...


class TokenService(Protocol):
    def create_access(self, user: AppUser) -> str: ...

    def decode(self, token: str) -> dict | None:
        """Claims del token, o None si no es válido."""
        ...


class RefreshSessionStore(Protocol):
    def create(self, user_id: int, username: str, rol: str) -> str:
        """Devuelve el token en claro (única vez que existe)."""
        ...

    def validate_and_rotate(self, token: str) -> tuple[str, Session] | None: ...

    def revoke(self, token: str) -> None: ...

    def revoke_user(self, user_id: int) -> int: ...

    def purge_expired(self) -> int: ...


class AccessBlacklist(Protocol):
    def revoke(self, jti: str, exp: int) -> None: ...

    def is_revoked(self, jti: str | None) -> bool: ...


class LoginLockout(Protocol):
    lockout_minutes: int

    def seconds_left(self, key: str, ip: str | None) -> int: ...

    def record_failure(self, key: str, ip: str | None) -> tuple[int, bool]:
        """(intentos en la ventana, se bloqueó ahora)."""
        ...

    def reset(self, key: str, ip: str | None) -> None: ...

    def clear(self, key: str) -> None:
        """Quita los fallos de la cuenta desde todas las IP."""
        ...


class TotpService(Protocol):
    def new_secret(self) -> str: ...

    def provisioning_uri(self, secret: str, name: str) -> str: ...

    def verify(self, secret: str, code: str) -> bool: ...


class Cipher(Protocol):
    def seal(self, secret: str) -> str: ...

    def open(self, stored: str | None) -> str | None:
        """Secreto en claro, o None si no hay o no se puede descifrar."""
        ...

    def is_sealed(self, stored: str) -> bool: ...


class CodeHasher(Protocol):
    def digest(self, message: str) -> str:
        """HMAC-SHA256 en hexadecimal con la clave del servidor."""
        ...


class EmailCodeStore(Protocol):
    """Códigos de verificación de correo (`email_verifications`)."""

    def start(self, user_id: int, code_hash: str, expires_at: datetime) -> None:
        """Crea o reemplaza el código de la cuenta y reinicia los intentos."""
        ...

    def rotate(self, user_id: int, code_hash: str, expires_at: datetime, now: datetime) -> bool:
        """Reemplaza el código si los límites de envío lo permiten (False si no)."""
        ...

    def confirm(self, user_id: int, code_hash: str, now: datetime) -> bool:
        """Si el código vale, marca el correo como verificado y lo borra; si no,
        gasta un intento."""
        ...

    def purge_stale_pending_accounts(self, cutoff: datetime) -> int:
        """Borra las cuentas sin confirmar cuyo código se creó antes de `cutoff`."""
        ...


class PasswordResetStore(Protocol):
    """Códigos para restablecer la contraseña (`password_resets`) y bloqueo de
    peticiones por correo (`password_reset_requests`)."""

    def count_request(self, email_key: str, now: datetime) -> None:
        """Cuenta una petición para el correo; lanza RateLimited si está bloqueado."""
        ...

    def rotate(self, user_id: int, code_hash: str, expires_at: datetime, now: datetime) -> bool:
        """Crea o reemplaza el código si los límites de envío lo permiten (False si no)."""
        ...

    def check(self, user_id: int, code_hash: str, now: datetime) -> bool:
        """Comprueba el código sin gastarlo; un fallo gasta un intento."""
        ...

    def reset(self, user_id: int, code_hash: str, now: datetime, password_hash: str) -> bool:
        """Si el código vale, cambia la contraseña y borra el código; si no,
        gasta un intento."""
        ...

    def purge_expired(self, cutoff: datetime, now: datetime) -> int:
        """Borra códigos vencidos antes de `cutoff` y bloqueos ya terminados."""
        ...


class EmailTemplates(Protocol):
    """Cada plantilla devuelve (asunto, html, texto)."""

    def verification_code(self, username: str, code: str, minutes: int) -> tuple[str, str, str]: ...

    def account_exists(self) -> tuple[str, str, str]: ...

    def password_reset_code(self, username: str, code: str, minutes: int) -> tuple[str, str, str]: ...

    def password_changed(self, username: str) -> tuple[str, str, str]: ...
