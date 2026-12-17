"""Rate limiting de la API (slowapi).

El límite se aplica por IP del cliente (`request.client.host`). Solo un
proxy de confianza puede cambiarla, a través de `ProxyHeadersMiddleware`.
"""

from __future__ import annotations

import time
from threading import Lock

from slowapi import Limiter

_RATE_LIMIT_ALERT_COOLDOWN_SECONDS = 300
_last_alert_at = 0.0
_alert_lock = Lock()


def client_address(request) -> str:
    """IP del cliente que conecta.

    Nunca se lee `X-Forwarded-For` aquí: cualquiera puede enviar esa cabecera.
    Si delante hay un proxy de confianza (`FORWARDED_ALLOW_IPS`), el
    middleware de proxy de la app ya ha puesto en `request.client` la IP que
    ese proxy indica; en cualquier otro caso es la IP de la conexión.
    """
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


# Nombre anterior, usado por el middleware y las pruebas.
_client_address = client_address


def should_log_rate_limit() -> bool:
    """True si se debe registrar el evento (como máximo una vez cada 5 minutos)."""
    global _last_alert_at
    with _alert_lock:
        now = time.time()
        if now - _last_alert_at < _RATE_LIMIT_ALERT_COOLDOWN_SECONDS:
            return False
        _last_alert_at = now
        return True


limiter = Limiter(key_func=client_address)
