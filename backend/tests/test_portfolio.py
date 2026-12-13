"""Tests de la simulación y comparación de carteras."""

from __future__ import annotations

from app.data import catalog
from app.schemas.comparison import (
    Holding,
    Period,
    PortfolioSpec,
    RebalanceFrequency,
)
from app.services.portfolio import build_portfolio_comparison

_AXA = "FR0000447823"
_AMUNDI = "LU1706854152"
_SP500 = "IE00BYX5MX67"


def _portfolio(name: str, holdings: list[tuple[str, float]]) -> PortfolioSpec:
    return PortfolioSpec(
        name=name,
        holdings=[Holding(isin=isin, weight=w) for isin, w in holdings],
    )


def test_single_fund_portfolio_rebased_to_zero():
    catalog.clear_cache()
    spec = _portfolio("Solo AXA", [(_AXA, 100.0)])
    result = build_portfolio_comparison(
        [spec], Period.common, rebalance=RebalanceFrequency.annual
    )
    assert len(result.series) == 1
    assert abs(result.series[0].points[0].value) < 1e-9


def test_compares_multiple_portfolios():
    catalog.clear_cache()
    p1 = _portfolio("Mixta", [(_AXA, 60.0), (_AMUNDI, 40.0)])
    p2 = _portfolio("Solo Amundi", [(_AMUNDI, 100.0)])
    result = build_portfolio_comparison(
        [p1, p2], Period.common, rebalance=RebalanceFrequency.buy_and_hold
    )
    assert len(result.series) == 2


def test_rebalance_frequency_changes_result():
    catalog.clear_cache()
    spec = _portfolio("50/50", [(_SP500, 50.0), (_AXA, 50.0)])
    daily = build_portfolio_comparison(
        [spec], Period.common, rebalance=RebalanceFrequency.daily
    ).series[0].return_pct
    buy_hold = build_portfolio_comparison(
        [spec], Period.common, rebalance=RebalanceFrequency.buy_and_hold
    ).series[0].return_pct
    assert daily != buy_hold


def test_empty_portfolio_is_skipped():
    catalog.clear_cache()
    result = build_portfolio_comparison(
        [_portfolio("Vacía", [])], Period.common
    )
    assert result.series == []


def test_repeated_fund_adds_up_its_weights():
    catalog.clear_cache()
    repeated = _portfolio("Repetido", [(_SP500, 30.0), (_AXA, 40.0), (_SP500, 30.0)])
    merged = _portfolio("Sumado", [(_SP500, 60.0), (_AXA, 40.0)])
    a, b = build_portfolio_comparison([repeated, merged], Period.common).series
    assert a.return_pct == b.return_pct
    assert a.points == b.points
