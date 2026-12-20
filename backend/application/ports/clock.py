"""Puerto del reloj."""

from __future__ import annotations

from typing import Protocol


class Clock(Protocol):
    def now(self) -> float:
        """Segundos desde la época (como `time.time()`)."""
        ...
