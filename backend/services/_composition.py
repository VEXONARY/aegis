"""Acceso perezoso a AppModule para las fachadas heredadas (Task 9 las borra).

Se importa al llamar: los controllers de los módulos importan estas fachadas
y `app_module` importa los controllers (ciclo de imports).
"""

from __future__ import annotations


def get_app_module():
    from app_module import get_app_module as _get_app_module

    return _get_app_module()
