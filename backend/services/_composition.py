"""Acceso perezoso a la raíz de composición para las fachadas heredadas.

Se importa al llamar: los controllers de los módulos importan estas fachadas
y la raíz de composición importa los controllers (ciclo de imports).
"""

from __future__ import annotations


def get_container():
    from bootstrap.container import get_container as _get_container

    return _get_container()
