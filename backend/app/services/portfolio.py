"""Comparación de carteras: simula la rentabilidad de carteras de fondos.

Una cartera es un conjunto de fondos con pesos. La rentabilidad se simula
según la frecuencia de rebalanceo elegida:

- ``buy_and_hold``: se invierten los pesos al inicio y se dejan derivar.
- ``daily`` / ``monthly`` / ``quarterly`` / ``annual``: en cada fecha de
  rebalanceo se restauran los pesos objetivo.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import polars as pl

from app.data import catalog
from app.schemas.comparison import (
    Period,
    PortfolioComparisonResponse,
    PortfolioSeries,
    PortfolioSpec,
    RebalanceFrequency,
    SeriesPoint,
)
from app.services.periods import downsample, period_return, resolve_window


def _is_rebalance(prev: date, cur: date, freq: RebalanceFrequency) -> bool:
    """Indica si entre ``prev`` y ``cur`` se cruza una frontera de rebalanceo."""
    if freq == RebalanceFrequency.buy_and_hold:
        return False
    if freq == RebalanceFrequency.daily:
        return True
    if freq == RebalanceFrequency.monthly:
        return (prev.year, prev.month) != (cur.year, cur.month)
    if freq == RebalanceFrequency.quarterly:
        return (prev.year, (prev.month - 1) // 3) != (cur.year, (cur.month - 1) // 3)
    if freq == RebalanceFrequency.annual:
        return prev.year != cur.year
    return False


def _aligned_navs(isins: list[str]) -> tuple[list[str], pl.DataFrame]:
    """DataFrame ancho (date + columna por ISIN) con las fechas comunes a todos.

    Devuelve los ISINs que realmente tienen datos y el DataFrame alineado.
    """
    data = catalog.get_total_returns(isins)
    if data.height == 0:
        return [], pl.DataFrame()
    wide = (
        data.pivot(on="isin", index="date", values="total_return")
        .drop_nulls()
        .sort("date")
    )
    present = [i for i in isins if i in wide.columns]
    return present, wide


def _simulate(
    dates: list[date],
    navs: np.ndarray,
    weights: np.ndarray,
    freq: RebalanceFrequency,
) -> np.ndarray:
    """Simula el índice de la cartera (base 1.0) a partir de la matriz de NAVs."""
    target = weights / weights.sum()
    rel = navs[1:] / navs[:-1]  # factores de crecimiento diarios por fondo
    index = np.empty(len(dates))
    index[0] = 1.0
    weight = target.copy()
    for t in range(1, len(dates)):
        growth = rel[t - 1]
        gross = float(weight @ growth)
        index[t] = index[t - 1] * gross
        weight = (weight * growth) / gross  # deriva de los pesos
        if _is_rebalance(dates[t - 1], dates[t], freq):
            weight = target.copy()
    return index


def _simulate_portfolio(
    spec: PortfolioSpec, freq: RebalanceFrequency
) -> tuple[list[date], np.ndarray] | None:
    """Simula una cartera sobre todo su histórico. None si no hay datos."""
    # Un fondo repetido en la cartera cuenta como uno solo con la suma de sus pesos.
    targets: dict[str, float] = {}
    for h in spec.holdings:
        if h.isin and h.weight > 0:
            targets[h.isin] = targets.get(h.isin, 0.0) + h.weight
    if not targets:
        return None
    present, wide = _aligned_navs(list(targets))
    if len(present) == 0 or wide.height < 2:
        return None

    weights = np.array([targets[isin] for isin in present], dtype=float)
    dates = wide["date"].to_list()
    navs = wide.select(present).to_numpy()
    return dates, _simulate(dates, navs, weights, freq)


def build_portfolio_comparison(
    portfolios: list[PortfolioSpec],
    period: Period = Period.common,
    date_from: date | None = None,
    date_to: date | None = None,
    rebalance: RebalanceFrequency = RebalanceFrequency.annual,
) -> PortfolioComparisonResponse:
    """Construye la comparación de las carteras indicadas para un periodo."""
    today = date.today()

    simulated: list[tuple[str, list[date], np.ndarray]] = []
    for spec in portfolios:
        result = _simulate_portfolio(spec, rebalance)
        if result is not None:
            simulated.append((spec.name, result[0], result[1]))

    if not simulated:
        return PortfolioComparisonResponse(
            period=period,
            resolved_from=None,
            resolved_to=None,
            rebalance=rebalance,
            series=[],
        )

    # Inicio común = el inicio más tardío entre las carteras.
    common_start = max(dates[0] for _, dates, _ in simulated)
    win_from, win_to = resolve_window(period, date_from, date_to, common_start, today)

    series: list[PortfolioSeries] = []
    for name, dates, index in simulated:
        start = win_from if win_from is not None else dates[0]
        df = pl.DataFrame({"date": dates, "index": index}).filter(
            (pl.col("date") >= start) & (pl.col("date") <= win_to)
        )
        if df.height < 2:
            continue

        base = df["index"][0]
        first_date = df["date"][0]
        last_date = df["date"][-1]
        ret, annualized = period_return(
            base, df["index"][-1], first_date, last_date
        )
        chart = downsample(df).with_columns(
            ((pl.col("index") / base - 1.0) * 100.0).alias("value")
        )
        series.append(
            PortfolioSeries(
                name=name,
                points=[
                    SeriesPoint(date=d, value=v)
                    for d, v in zip(chart["date"], chart["value"], strict=True)
                ],
                return_pct=ret,
                annualized=annualized,
                period_from=first_date,
                period_to=last_date,
            )
        )

    return PortfolioComparisonResponse(
        period=period,
        resolved_from=None if period is Period.full else win_from,
        resolved_to=win_to,
        rebalance=rebalance,
        series=series,
    )
