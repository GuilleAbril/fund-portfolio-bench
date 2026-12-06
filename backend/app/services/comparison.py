"""Comparación de fondos: series de rentabilidad acumulada y métrica por fondo."""

from __future__ import annotations

from datetime import date

import polars as pl

from app.data import catalog
from app.schemas.comparison import (
    ComparisonResponse,
    FundSeries,
    Period,
    SeriesPoint,
)
from app.services.periods import downsample, period_return, resolve_window


def _to_points(data: pl.DataFrame, base: float) -> list[SeriesPoint]:
    """Convierte un tramo en puntos de rentabilidad acumulada (% sobre base)."""
    chart = downsample(data).with_columns(
        ((pl.col("total_return") / base - 1.0) * 100.0).alias("value")
    )
    return [
        SeriesPoint(date=d, value=v)
        for d, v in zip(chart["date"], chart["value"], strict=True)
    ]


def build_comparison(
    isins: list[str],
    period: Period = Period.common,
    date_from: date | None = None,
    date_to: date | None = None,
) -> ComparisonResponse:
    """Construye la comparación de los fondos indicados para un periodo."""
    today = date.today()
    data = catalog.get_total_returns(isins)
    fund_map = catalog.get_fund_map(isins)

    if data.height == 0:
        return ComparisonResponse(
            period=period, resolved_from=None, resolved_to=None, series=[]
        )

    # Inicio común = la fecha de inicio más tardía entre los fondos elegidos.
    firsts = data.group_by("isin").agg(pl.col("date").min().alias("first"))
    common_start = firsts["first"].max()
    win_from, win_to = resolve_window(period, date_from, date_to, common_start, today)

    series: list[FundSeries] = []
    for isin in isins:
        sub = data.filter(pl.col("isin") == isin).sort("date")
        if sub.height == 0:
            continue

        # En histórico completo cada fondo arranca en su propia fecha.
        start = win_from if win_from is not None else sub["date"][0]
        clipped = sub.filter(
            (pl.col("date") >= start) & (pl.col("date") <= win_to)
        )
        if clipped.height < 2:
            continue

        base = clipped["total_return"][0]
        first_date = clipped["date"][0]
        last_date = clipped["date"][-1]
        ret, annualized = period_return(
            base, clipped["total_return"][-1], first_date, last_date
        )
        meta = fund_map.get(isin)
        series.append(
            FundSeries(
                isin=isin,
                name=meta.name if meta else isin,
                points=_to_points(clipped, base),
                return_pct=ret,
                annualized=annualized,
                period_from=first_date,
                period_to=last_date,
            )
        )

    return ComparisonResponse(
        period=period,
        resolved_from=None if period is Period.full else win_from,
        resolved_to=win_to,
        series=series,
    )
