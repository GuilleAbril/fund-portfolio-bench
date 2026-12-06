"""Modelos Pydantic para la comparación de fondos y de carteras."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Period(StrEnum):
    """Periodos de comparación disponibles."""

    full = "historico_completo"  # cada serie desde su propio inicio
    common = "inicio_comun"  # desde la fecha de inicio común (por defecto)
    ytd = "ytd"
    y1 = "1a"
    y3 = "3a"
    y5 = "5a"
    custom = "custom"  # rango date_from / date_to


class RebalanceFrequency(StrEnum):
    """Frecuencia de rebalanceo de una cartera."""

    monthly = "mensual"
    quarterly = "trimestral"
    annual = "anual"  # por defecto
    buy_and_hold = "buy_and_hold"  # pesos iniciales fijos, sin rebalanceo
    daily = "diario"


class SeriesPoint(BaseModel):
    """Un punto de una serie de rentabilidad acumulada."""

    date: date
    value: float  # rentabilidad acumulada en %, rebasada a 0 en el origen


class _ComparedSeries(BaseModel):
    """Campos comunes a una serie de fondo o de cartera."""

    points: list[SeriesPoint]
    return_pct: float  # CAGR (si annualized) o rentabilidad del periodo
    annualized: bool  # True => return_pct es CAGR; False => rentabilidad de periodo
    period_from: date
    period_to: date


# --- Comparación de fondos ---


class CompareRequest(BaseModel):
    isins: list[str]
    period: Period = Period.common
    date_from: date | None = None
    date_to: date | None = None


class FundSeries(_ComparedSeries):
    isin: str
    name: str


class ComparisonResponse(BaseModel):
    period: Period
    resolved_from: date | None  # None en histórico completo (inicio por fondo)
    resolved_to: date | None
    series: list[FundSeries]


# --- Comparación de carteras ---


class Holding(BaseModel):
    isin: str
    weight: float = Field(ge=0)  # peso en %


class PortfolioSpec(BaseModel):
    name: str
    holdings: list[Holding]


class PortfolioCompareRequest(BaseModel):
    portfolios: list[PortfolioSpec]
    period: Period = Period.common
    date_from: date | None = None
    date_to: date | None = None
    rebalance: RebalanceFrequency = RebalanceFrequency.annual


class PortfolioSeries(_ComparedSeries):
    name: str


class PortfolioComparisonResponse(BaseModel):
    period: Period
    resolved_from: date | None
    resolved_to: date | None
    rebalance: RebalanceFrequency
    series: list[PortfolioSeries]
