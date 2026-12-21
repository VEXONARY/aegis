"""Worker de los backups pedidos desde la app.

Recibe de la composición (`BackupsModule.requested_jobs_worker`) el caso de uso que ejecuta el siguiente
trabajo en cola; aquí solo vive el bucle asíncrono.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable


async def run_forever(run_next_job: Callable[[], bool]) -> None:
    """Ejecuta trabajos en un hilo; si la cola está vacía, espera un segundo."""
    while True:
        ran = await asyncio.to_thread(run_next_job)
        if not ran:
            await asyncio.sleep(1)
