"""Cálculo de métricas de rendimiento y riesgo con Polars.

Todas las funciones operan sobre un DataFrame con el esquema:

    isin: str, date: date, total_return: float

``total_return`` es un índice de rentabilidad total (nivel). El retorno es el
retorno simple entre observaciones consecutivas; la anualización usa
``trading_days_per_year`` (252 por defecto).
"""

from __future__ import annotations

import polars as pl

from app.core.config import settings

# Esquema esperado de los DataFrame de entrada.
TOTAL_RETURN_SCHEMA: dict[str, pl.DataType] = {
    "isin": pl.Utf8,
    "date": pl.Date,
    "total_return": pl.Float64,
}


def compute_returns(data: pl.DataFrame) -> pl.DataFrame:
    """Añade la columna ``return`` (retorno simple) por ISIN."""
    return data.sort("isin", "date").with_columns(
        pl.col("total_return").pct_change().over("isin").alias("return")
    )


def rebased(data: pl.DataFrame, base: float = 100.0) -> pl.DataFrame:
    """Reescala cada serie a una base común (por defecto 100) en su origen."""
    return data.sort("isin", "date").with_columns(
        (pl.col("total_return") / pl.col("total_return").first().over("isin") * base)
        .alias("rebased")
    )


def drawdown_series(data: pl.DataFrame) -> pl.DataFrame:
    """Añade la columna ``drawdown`` (caída desde el máximo previo) por ISIN."""
    return data.sort("isin", "date").with_columns(
        (pl.col("total_return") / pl.col("total_return").cum_max().over("isin") - 1.0)
        .alias("drawdown")
    )


def metrics_table(
    data: pl.DataFrame,
    *,
    periods_per_year: int | None = None,
    risk_free_rate: float | None = None,
) -> pl.DataFrame:
    """Calcula una tabla de métricas, una fila por ISIN."""
    ppy = periods_per_year or settings.trading_days_per_year
    rf = risk_free_rate if risk_free_rate is not None else settings.risk_free_rate

    data = data.sort("isin", "date")
    ret = pl.col("total_return").pct_change()
    drawdown = pl.col("total_return") / pl.col("total_return").cum_max() - 1.0

    agg = data.group_by("isin", maintain_order=True).agg(
        start_date=pl.col("date").first(),
        end_date=pl.col("date").last(),
        start_value=pl.col("total_return").first(),
        end_value=pl.col("total_return").last(),
        observations=pl.len(),
        total_return=pl.col("total_return").last() / pl.col("total_return").first()
        - 1.0,
        mean_return=ret.mean(),
        ann_volatility=ret.std() * (ppy**0.5),
        downside_volatility=ret.filter(ret < 0).std() * (ppy**0.5),
        max_drawdown=drawdown.min(),
        best_period=ret.max(),
        worst_period=ret.min(),
    )

    return (
        agg.with_columns(
            ann_return=(pl.col("mean_return") + 1.0) ** ppy - 1.0,
            cagr=pl.when(pl.col("observations") > 1)
            .then(
                (pl.col("end_value") / pl.col("start_value"))
                ** (ppy / (pl.col("observations") - 1))
                - 1.0
            )
            .otherwise(None),
        )
        .with_columns(
            sharpe=pl.when(pl.col("ann_volatility") > 0)
            .then((pl.col("ann_return") - rf) / pl.col("ann_volatility"))
            .otherwise(None),
            sortino=pl.when(pl.col("downside_volatility") > 0)
            .then((pl.col("ann_return") - rf) / pl.col("downside_volatility"))
            .otherwise(None),
        )
        .drop("mean_return", "start_value", "end_value")
    )
