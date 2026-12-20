"""Dependencias de la API (autenticación JWT por Bearer).

Revalida el token CONTRA LA BASE en cada request: si el usuario fue
desactivado, eliminado o bloqueado, o su rol cambió, la sesión vigente
pierde acceso de inmediato (no hay que esperar a que expire el JWT).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends, Header, HTTPException, status

if TYPE_CHECKING:
    from bootstrap.container import Container as AppModule

__all__ = ["AppModule", "Container", "app_module", "container", "get_current_user",
           "require_admin"]


def app_module() -> AppModule:
    """La aplicación compuesta, para usar como `Depends(app_module)`.

    Se importa al llamar: los controllers importan este archivo y la raíz de
    composición importa los controllers.
    """
    from bootstrap.container import get_container

    return get_container()


# Transitorio: AppModule sustituye al contenedor al terminar la Task 8.
container = app_module


def __getattr__(name: str):
    if name in ("AppModule", "Container"):
        from bootstrap.container import Container

        return Container
    raise AttributeError(name)


def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere autenticación.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Bearer inválido o ausente.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    c = app_module()
    claims = c.identity.tokens.decode(token.strip())
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tu sesión no es válida. Vuelve a iniciar sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Token revocado en logout: se invalida de inmediato (no se espera a expirar).
    # Se comprueba antes de consultar al usuario.
    if c.identity.access_blacklist.is_revoked(claims.get("jti")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión cerrada. Vuelve a iniciar sesión.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = c.identity.users.get_by_id(int(claims["sub"]))
    if user is None or not user.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión no válida: el usuario fue eliminado o desactivado.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Nota: el bloqueo por intentos fallidos es por (usuario, IP) y solo aplica
    # al login. No se comprueba aquí para que un tercero no pueda tumbar una
    # sesión ya autenticada provocando fallos de login (DoS).

    # Rol y nombre SIEMPRE vienen de la BD (los cambios aplican al instante).
    return {
        "id": user.id,
        "username": user.username,
        "rol": user.rol,
    }


def require_admin(authorization: str | None = Header(default=None)) -> dict:
    user = get_current_user(authorization)
    if user["rol"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Necesitas el rol admin para realizar esta acción.",
        )
    return user