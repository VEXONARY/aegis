"""Límite por usuario de las pruebas de conexión a bases.

Cada prueba hace que el servidor intente conectar a un host elegido por el
usuario; sin límite podría usarse para probar contraseñas o explorar
servicios. Vive en memoria (un solo proceso): la instancia la crea
ProjectsModule.
"""

from __future__ import annotations

import threading
import time

MAX_TESTS_PER_MINUTE = 10
MAX_TESTS_PER_HOUR = 60


class InMemoryConnectionLimiter:
    def __init__(self) -> None:
        self._tests: dict[int, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, user_id: int) -> bool:
        """Registra una prueba del usuario; False si supera el límite."""
        now = time.time()
        with self._lock:
            stamps = [t for t in self._tests.get(user_id, []) if now - t < 3600]
            last_minute = sum(1 for t in stamps if now - t < 60)
            if last_minute >= MAX_TESTS_PER_MINUTE or len(stamps) >= MAX_TESTS_PER_HOUR:
                self._tests[user_id] = stamps
                return False
            stamps.append(now)
            self._tests[user_id] = stamps
            if len(self._tests) > 5000:
                for key in [k for k, v in self._tests.items() if not v or now - v[-1] >= 3600]:
                    self._tests.pop(key, None)
            return True

    def reset(self) -> None:
        with self._lock:
            self._tests.clear()
