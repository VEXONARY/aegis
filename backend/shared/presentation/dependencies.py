"""Dependencias de la API (autenticación JWT por Bearer).

`get_current_user` solo lee la cabecera `Authorization`; la validación del
token (firma, revocación y usuario activo, siempre contra la base) es el
caso de uso `identity.resolve_session`. Aquí se traduce su `Unauthorized`
a 401 con `WWW-Authenticate: Bearer`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Depends, Header, HTTPException, status

from shared.domain.errors import Unauthorized

if TYPE_CHECKING:
    from app_module import AppModule

__all__ = ["AppModule", "app_module", "get_current_user", "require_admin"]


def app_module() -> AppModule:
    """La aplicación compuesta, para usar como `Depends(app_module)`.

    Se importa al llamar: los controllers importan este archivo y
    `app_module` importa los controllers.
    """
    from app_module import get_app_module

    return get_app_module()


def __getattr__(name: str):
    """`AppModule` también se puede importar de aquí (los controllers lo usan
    en sus anotaciones sin importar `app_module`)."""
    if name == "AppModule":
        from app_module import AppModule

        return AppModule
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
    try:
        return app_module().identity.resolve_session.execute(token.strip())
    except Unauthorized as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


def require_admin(authorization: str | None = Header(default=None)) -> dict:
    user = get_current_user(authorization)
    if user["rol"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Necesitas el rol admin para realizar esta acción.",
        )
    return user