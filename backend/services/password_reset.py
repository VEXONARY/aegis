"""Fachada temporal: se elimina en la Task 9.

`main.py` todavía llama a `purge_expired()` en la purga de retención.
"""

from __future__ import annotations

from services._composition import get_app_module


def purge_expired() -> int:
    """Borra códigos vencidos hace más de un día."""
    return get_app_module().identity.purge_identity.execute()
