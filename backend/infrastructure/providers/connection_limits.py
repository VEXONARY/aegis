"""Límite por usuario de las pruebas de conexión a bases.

Cada prueba hace que el servidor intente conectar a un host elegido por el
usuario; sin límite podría usarse para probar contraseñas o explorar
servicios. Vive en memoria (un solo proceso).
"""

from __future__ import annotations

import threading
import time

MAX_TESTS_PER_MINUTE = 10
MAX_TESTS_PER_HOUR = 60

_tests: dict[int, list[float]] = {}
_lock = threading.Lock()


def allow(user_id: int) -> bool:
    """Registra una prueba del usuario; False si supera el límite."""
    now = time.time()
    with _lock:
        stamps = [t for t in _tests.get(user_id, []) if now - t < 3600]
        last_minute = sum(1 for t in stamps if now - t < 60)
        if last_minute >= MAX_TESTS_PER_MINUTE or len(stamps) >= MAX_TESTS_PER_HOUR:
            _tests[user_id] = stamps
            return False
        stamps.append(now)
        _tests[user_id] = stamps
        if len(_tests) > 5000:
            for key in [k for k, v in _tests.items() if not v or now - v[-1] >= 3600]:
                _tests.pop(key, None)
        return True


def reset() -> None:
    with _lock:
        _tests.clear()
