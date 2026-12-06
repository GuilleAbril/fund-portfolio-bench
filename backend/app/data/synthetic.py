"""Generador de cotizaciones sintéticas para desarrollo y tests.

Produce series deterministas por ISIN mediante un movimiento browniano
geométrico. La columna ``total_return`` es la cotización del fondo (un nivel
de precio, a su propia escala — no normalizado); la comparación la rebasa.
Cada serie va desde la ``start_date`` del fondo hasta hoy.
"""

from __future__ import annotations

import hashlib
from datetime import date

import numpy as np
import polars as pl

from app.schemas.funds import Fund

_DEFAULT_START = date(2010, 1, 1)

# Palabras clave del nombre -> perfil (retorno, volatilidad) anualizados.
_MONEY_KW = (
    "court terme", "trésorerie", "tresorerie", "ultra short", "short duration",
    "short-term", "short term", "floating", "corto plazo", "6 meses",
    "sécurité", "securite", "money",
)
_EQUITY_KW = (
    "msci", "s&p", "emerging", "europe index", "world index", "stock",
    "crecimiento", "gamma global", "helium",
)
_MIXED_KW = ("equilibrado", "conservadora", "global", "valor")


def _seed(isin: str) -> int:
    """Semilla estable derivada del ISIN (series reproducibles)."""
    return int.from_bytes(hashlib.md5(isin.encode()).digest()[:4], "big")


def _params(name: str) -> tuple[float, float]:
    """(retorno, volatilidad) anualizados según palabras clave del nombre."""
    n = name.lower()
    if any(kw in n for kw in _MONEY_KW):
        return (0.020, 0.012)
    if any(kw in n for kw in _EQUITY_KW):
        return (0.085, 0.160)
    if any(kw in n for kw in _MIXED_KW):
        return (0.045, 0.070)
    return (0.030, 0.040)


def _business_days(start: date, end: date) -> pl.Series:
    """Días laborables (lunes a viernes) entre dos fechas."""
    days = pl.date_range(start, end, interval="1d", eager=True)
    return days.filter(days.dt.weekday() <= 5)


def generate_total_returns(funds: list[Fund], end: date | None = None) -> pl.DataFrame:
    """Genera un DataFrame (isin, date, total_return) para los fondos indicados."""
    end = end or date.today()
    dt = 1.0 / 252.0
    frames: list[pl.DataFrame] = []

    for fund in funds:
        start = fund.start_date or _DEFAULT_START
        if start > end:
            continue
        days = _business_days(start, end)
        n = len(days)
        if n == 0:
            continue
        mu, sigma = _params(fund.name)
        seed = _seed(fund.isin)
        rng = np.random.default_rng(seed)
        shocks = rng.normal((mu - 0.5 * sigma**2) * dt, sigma * np.sqrt(dt), n)
        # Precio inicial variado por fondo (escala realista, no base 100).
        base_price = 5.0 + seed % 2000
        level = base_price * np.exp(np.cumsum(shocks))
        frames.append(
            pl.DataFrame(
                {
                    "isin": pl.Series([fund.isin] * n, dtype=pl.Utf8),
                    "date": days,
                    "total_return": pl.Series(level, dtype=pl.Float64),
                }
            )
        )

    if not frames:
        return pl.DataFrame(
            schema={"isin": pl.Utf8, "date": pl.Date, "total_return": pl.Float64}
        )
    return pl.concat(frames)
