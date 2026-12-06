"""Utilidades compartidas para resolver periodos de comparación.

Las usan tanto la comparación de fondos como la de carteras.
"""

from __future__ import annotations

import math
from datetime import date

import polars as pl

from app.schemas.comparison import Period

DAYS_PER_YEAR = 365.25
# Nº máximo de puntos por serie enviados al frontend (la métrica se calcula
# siempre con la serie completa, el muestreo solo afecta al dibujo).
MAX_POINTS = 600


def minus_years(d: date, years: int) -> date:
    """Resta ``years`` años a una fecha, ajustando el 29 de febrero."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def resolve_window(
    period: Period,
    date_from: date | None,
    date_to: date | None,
    common_start: date,
    today: date,
) -> tuple[date | None, date]:
    """Devuelve (inicio, fin) del periodo.

    Un ``inicio`` ``None`` significa "cada serie desde su propio inicio"
    (modo histórico completo).
    """
    end = date_to or today
    if period is Period.full:
        return None, end
    if period is Period.common:
        return common_start, end
    if period is Period.ytd:
        return date(end.year, 1, 1), end
    if period is Period.y1:
        return minus_years(end, 1), end
    if period is Period.y3:
        return minus_years(end, 3), end
    if period is Period.y5:
        return minus_years(end, 5), end
    if period is Period.custom:
        return (date_from or common_start), end
    return common_start, end


def period_return(
    first_nav: float, last_nav: float, first_date: date, last_date: date
) -> tuple[float, bool]:
    """Rentabilidad del periodo.

    Si el periodo abarca un año o más devuelve el CAGR (anualizado); si es
    menor de un año devuelve la rentabilidad simple del periodo. El segundo
    elemento indica si el valor está anualizado (CAGR).
    """
    years = (last_date - first_date).days / DAYS_PER_YEAR
    growth = last_nav / first_nav
    if years >= 1.0:
        return growth ** (1.0 / years) - 1.0, True
    return growth - 1.0, False


def downsample(df: pl.DataFrame, max_points: int = MAX_POINTS) -> pl.DataFrame:
    """Reduce el nº de filas conservando el primer y el último punto."""
    height = df.height
    if height <= max_points:
        return df
    step = math.ceil(height / max_points)
    idx = list(range(0, height, step))
    if idx[-1] != height - 1:
        idx.append(height - 1)
    return df[idx]
