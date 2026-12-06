"""Lectura de la tabla Delta de cotizaciones, particionada por ISIN.

La misma ruta de código sirve para local (carpeta ``data/``) y para GCP
(URI ``gs://``). En local, si la tabla no existe y ``seed_synthetic`` está
activo, se genera una tabla Delta sintética para poder ejecutar y testear
sin GCP.

Esquema de la tabla: ``isin`` (partición), ``date``, ``total_return``.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from app.core.config import settings
from app.data import metadata_db, synthetic


def _is_gcs() -> bool:
    return settings.delta_table_path.startswith("gs://")


def _storage_options() -> dict[str, str] | None:
    """Opciones de almacenamiento para GCS (None en local o con ADC)."""
    if not _is_gcs():
        return None
    if settings.gcp_credentials_path:
        return {"google_service_account_path": settings.gcp_credentials_path}
    return None


def ensure_seeded() -> None:
    """Genera la tabla Delta sintética en local si falta (y seed_synthetic)."""
    if not settings.seed_synthetic or _is_gcs():
        return
    path = Path(settings.delta_table_path)
    if path.exists():
        return
    frame = synthetic.generate_total_returns(metadata_db.list_funds())
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.write_delta(
        str(path), delta_write_options={"partition_by": ["isin"]}
    )


def read_total_returns(isins: list[str]) -> pl.DataFrame:
    """Lee las series (isin, date, total_return) de los ISINs indicados.

    El filtro por ``isin`` se aplica sobre el ``LazyFrame`` para que delta-rs
    haga poda de particiones y solo lea las particiones necesarias.
    """
    ensure_seeded()
    lf = pl.scan_delta(
        settings.delta_table_path, storage_options=_storage_options()
    )
    return (
        lf.filter(pl.col("isin").is_in(isins))
        .select("isin", "date", "total_return")
        .sort("isin", "date")
        .collect()
    )
