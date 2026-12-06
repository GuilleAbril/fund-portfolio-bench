"""Fixtures compartidas de los tests.

Los tests se ejecutan contra datos sintéticos deterministas en un directorio
temporal, aislados de la tabla Delta real de ``backend/data/``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, timedelta

import polars as pl
import pytest

from app.core.config import settings


@pytest.fixture(scope="session", autouse=True)
def _isolated_data(tmp_path_factory: pytest.TempPathFactory):
    """Apunta la capa de datos a datos sintéticos en un directorio temporal."""
    data_dir = tmp_path_factory.mktemp("fpb_data")
    settings.delta_table_path = str(data_dir / "funds_total_return")
    settings.metadata_db_path = str(data_dir / "metadata_funds.db")
    settings.seed_synthetic = True
    yield


@pytest.fixture
def make_nav() -> Callable[..., pl.DataFrame]:
    """Devuelve una función que construye un DataFrame de cotizaciones de un ISIN.

    Las fechas son días consecutivos a partir de ``start``; las métricas solo
    dependen del orden y del número de observaciones, no del calendario.
    """

    def _make(
        isin: str,
        values: Sequence[float],
        start: date = date(2020, 1, 1),
    ) -> pl.DataFrame:
        dates = [start + timedelta(days=i) for i in range(len(values))]
        return pl.DataFrame(
            {
                "isin": pl.Series([isin] * len(values), dtype=pl.Utf8),
                "date": pl.Series(dates, dtype=pl.Date),
                "total_return": pl.Series(
                    [float(v) for v in values], dtype=pl.Float64
                ),
            }
        )

    return _make
