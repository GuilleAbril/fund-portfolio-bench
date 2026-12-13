"""Fachada de acceso a datos.

Combina los metadatos (SQLite) con las cotizaciones (tabla Delta, local o
GCS) tras una interfaz única, y cachea las lecturas de cotizaciones.
"""

from __future__ import annotations

import polars as pl

from app.core.cache import TTLCache
from app.core.config import settings
from app.data import delta_reader, featured, metadata_db
from app.schemas.funds import Fund

_cache = TTLCache(settings.cache_ttl_seconds)

_EMPTY = pl.DataFrame(
    schema={"isin": pl.Utf8, "date": pl.Date, "total_return": pl.Float64}
)


def get_funds() -> list[Fund]:
    """Catálogo completo de fondos."""
    return metadata_db.list_funds()


def get_featured_funds(limit: int = featured.DEFAULT_LIMIT) -> list[Fund]:
    """Fondos destacados (los más conocidos, un poco de cada categoría)."""
    candidates = [i for isins in featured.FEATURED_BY_CATEGORY.values() for i in isins]
    return featured.select_featured(get_fund_map(candidates), limit)


def search_funds(query: str, limit: int = 20) -> list[Fund]:
    """Fondos que coinciden con ``query`` (ISIN o nombre) para autocompletado."""
    if not query.strip():
        return metadata_db.list_funds()[:limit]
    return metadata_db.search_funds(query, limit)


def get_fund_map(isins: list[str]) -> dict[str, Fund]:
    """Mapa isin -> Fund para los ISINs indicados."""
    return {f.isin: f for f in metadata_db.get_funds(isins)}


def get_total_returns(isins: list[str]) -> pl.DataFrame:
    """Series (isin, date, total_return) de los ISINs indicados, con caché."""
    if not isins:
        return _EMPTY
    unique = sorted(set(isins))
    return _cache.get_or_set(
        ("funds_total_return", tuple(unique)),
        lambda: delta_reader.read_total_returns(unique),
    )


def clear_cache() -> None:
    """Vacía la caché de cotizaciones (útil en tests o tras recargar datos)."""
    _cache.clear()
    delta_reader.reset()
