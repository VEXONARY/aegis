"""Bloqueo de login por fuerza bruta, en memoria.

Fallos por (usuario, IP). El bloqueo es por IP de origen para que un tercero
no pueda dejar fuera de la cuenta a su dueño desde otra dirección (DoS por
lockout). Vive en memoria: reiniciar el proceso lo limpia, lo cual es
aceptable para un control anti fuerza bruta. IdentityModule crea una
instancia por AppModule.
"""

from __future__ import annotations

import threading

from modules.identity.application.ports import Clock

MAX_FAILED_ATTEMPTS = 8
LOCKOUT_MINUTES = 15
# Fallos sumados desde cualquier IP contra una misma cuenta. Es alto a
# propósito: frena ataques distribuidos sin que un tercero pueda dejar fuera
# al dueño con unos pocos intentos.
ACCOUNT_MAX_FAILED_ATTEMPTS = 30
_ANY_IP = "*"


def _failure_key(username: str, ip: str | None) -> tuple[str, str]:
    return ((username or "").strip().lower(), (ip or "").strip())


class InMemoryLoginLockout:
    lockout_minutes = LOCKOUT_MINUTES

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()

    def seconds_left(self, key: str, ip: str | None = None) -> int:
        """Segundos restantes de bloqueo para (usuario, IP) (0 si no está bloqueado).

        Solo se bloquea la combinación usuario + IP de origen: un atacante no puede
        dejar fuera al dueño de la cuenta desde otra dirección.
        """
        window = LOCKOUT_MINUTES * 60
        now = self._clock.now()
        remaining = 0
        with self._lock:
            for failure_key, limit in (
                (_failure_key(key, ip), MAX_FAILED_ATTEMPTS),
                (_failure_key(key, _ANY_IP), ACCOUNT_MAX_FAILED_ATTEMPTS),
            ):
                stamps = [t for t in self._failures.get(failure_key, []) if now - t < window]
                if len(stamps) < limit:
                    if not stamps:
                        self._failures.pop(failure_key, None)
                    continue
                self._failures[failure_key] = stamps
                remaining = max(remaining, int((max(stamps) + window) - now))
        return max(0, remaining)

    def record_failure(self, key: str, ip: str | None = None) -> tuple[int, bool]:
        """Registra un intento fallido para (usuario, IP).

        Devuelve (intentos_en_ventana, se_bloqueó_ahora). No distingue si el
        usuario existe: el llamador responde igual en todos los casos.
        """
        ip_key = _failure_key(key, ip)
        account_key = _failure_key(key, _ANY_IP)
        window = LOCKOUT_MINUTES * 60
        now = self._clock.now()
        with self._lock:
            self._prune_locked(now, window)
            stamps = [t for t in self._failures.get(ip_key, []) if now - t < window]
            stamps.append(now)
            self._failures[ip_key] = stamps
            account = [t for t in self._failures.get(account_key, []) if now - t < window]
            account.append(now)
            self._failures[account_key] = account
            attempts = len(stamps)
            return attempts, (attempts == MAX_FAILED_ATTEMPTS
                              or len(account) == ACCOUNT_MAX_FAILED_ATTEMPTS)

    def reset(self, key: str, ip: str | None = None) -> None:
        with self._lock:
            self._failures.pop(_failure_key(key, ip), None)

    def clear(self, key: str) -> None:
        """Quita los intentos fallidos de una cuenta desde todas las IP."""
        name = _failure_key(key, None)[0]
        with self._lock:
            for failure_key in [k for k in self._failures if k[0] == name]:
                del self._failures[failure_key]

    def _prune_locked(self, now: float, window: float) -> None:
        if len(self._failures) <= 5000:
            return
        for failure_key in list(self._failures):
            stamps = [t for t in self._failures[failure_key] if now - t < window]
            if stamps:
                self._failures[failure_key] = stamps
            else:
                del self._failures[failure_key]
