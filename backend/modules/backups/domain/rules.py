"""Reglas puras de los backups."""

from __future__ import annotations

import re


def filename_stamp(fecha) -> str:
    """«2026-12-14 23:31:03.4+00» → «2026-12-14_2331» (fecha UTC de la copia)."""
    match = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})", str(fecha or ""))
    return f"{match.group(1)}_{match.group(2)}{match.group(3)}" if match else "copia"


def download_filename(slug: str, fecha, file_format: str) -> str:
    """Nombre legible de la descarga: «ventas_2026-12-14_2331.dump»."""
    return f"{slug}_{filename_stamp(fecha)}.{file_format}"


def result_stats(counts: dict[str, int]) -> dict[str, int]:
    """Conteo por resultado → `{"backups_ok": n, "backups_error": m, ...}`."""
    stats = {"backups_ok": 0, "backups_error": 0}
    for resultado, total in counts.items():
        stats[f"backups_{resultado}"] = total
    return stats
