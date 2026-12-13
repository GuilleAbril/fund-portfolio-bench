"""Lectura de la tabla Delta de cotizaciones, particionada por ISIN.

La misma ruta de código sirve para local (carpeta ``data/``) y para GCP
(URI ``gs://``). En local, si la tabla no existe y ``seed_synthetic`` está
activo, se genera una tabla Delta sintética para poder ejecutar y testear
sin GCP.

Esquema de la tabla: ``isin`` (partición), ``date``, ``total_return``.

La ``DeltaTable`` se mantiene abierta entre lecturas: en GCS, abrirla (leer el
registro de transacciones) cuesta bastante más que leer los datos de los fondos.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import polars as pl
from deltalake import DeltaTable

from app.core.config import settings
from app.data import metadata_db, synthetic

log = logging.getLogger(__name__)

# Cada cuántos segundos, como mucho, se buscan versiones nuevas de la tabla.
REFRESH_SECONDS = 300.0

_lock = threading.Lock()
_table: DeltaTable | None = None
_table_path = ""
_checked_at = 0.0


def is_gcs() -> bool:
    return settings.delta_table_path.startswith("gs://")


def _storage_options() -> dict[str, str] | None:
    """Opciones de almacenamiento para GCS (None en local o con ADC)."""
    if not is_gcs():
        return None
    if settings.gcp_credentials_path:
        return {"google_service_account_path": settings.gcp_credentials_path}
    return None


def ensure_seeded() -> None:
    """Genera la tabla Delta sintética en local si falta (y seed_synthetic)."""
    if not settings.seed_synthetic or is_gcs():
        return
    path = Path(settings.delta_table_path)
    if path.exists():
        return
    frame = synthetic.generate_total_returns(metadata_db.list_funds())
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.write_delta(
        str(path), delta_write_options={"partition_by": ["isin"]}
    )


def open_table() -> DeltaTable:
    """Tabla Delta abierta, reutilizada entre peticiones.

    Como mucho cada ``REFRESH_SECONDS`` se incorporan las versiones nuevas, sin
    releer el registro entero.
    """
    global _table, _table_path, _checked_at
    ensure_seeded()
    path = settings.delta_table_path
    with _lock:
        now = time.monotonic()
        if _table is None or _table_path != path:
            _table = DeltaTable(path, storage_options=_storage_options())
            _table_path = path
            _checked_at = now
        elif now - _checked_at >= REFRESH_SECONDS:
            _checked_at = now  # si falla, no reintentar en cada petición
            try:
                _table.update_incremental()
            except Exception:
                log.exception("No se pudo refrescar la tabla Delta; se vuelve a abrir")
                _table = DeltaTable(path, storage_options=_storage_options())
        return _table


def reset() -> None:
    """Olvida la tabla abierta: la siguiente lectura la vuelve a abrir."""
    global _table
    with _lock:
        _table = None


def preload() -> None:
    """Abre la tabla en segundo plano para que no lo pague la primera comparación."""

    def _open() -> None:
        try:
            open_table()
        except Exception:
            log.exception("No se pudo abrir la tabla Delta al arrancar")

    threading.Thread(target=_open, name="delta-preload", daemon=True).start()


def _scan(source: str | DeltaTable, isins: list[str]) -> pl.DataFrame:
    return (
        pl.scan_delta(source, storage_options=_storage_options())
        .filter(pl.col("isin").is_in(isins))
        .select("isin", "date", "total_return")
        .sort("isin", "date")
        .collect()
    )


def read_total_returns(isins: list[str]) -> pl.DataFrame:
    """Lee las series (isin, date, total_return) de los ISINs indicados.

    El filtro por ``isin`` se aplica sobre el ``LazyFrame`` para que delta-rs
    haga poda de particiones y solo lea las particiones necesarias.
    """
    table = open_table()
    try:
        return _scan(table, isins)
    except Exception:
        # P. ej. se han resubido los datos y la tabla abierta apunta a ficheros que
        # ya no existen: se olvida y se lee desde la ruta, abriéndola de cero.
        log.exception("Falló la lectura con la tabla Delta abierta; se abre de nuevo")
        reset()
        return _scan(settings.delta_table_path, isins)
