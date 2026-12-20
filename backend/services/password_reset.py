"""Fachada temporal: se elimina en la Task 8.

`main.py` todavía llama a `purge_expired()` en la purga de retención.
"""

from __future__ import annotations

from services._composition import get_container


def purge_expired() -> int:
    """Borra códigos vencidos hace más de un día."""
    return get_container().identity.purge_identity.execute()
