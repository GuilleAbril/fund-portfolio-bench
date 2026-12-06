"""Tests de la comparación de fondos y la resolución de periodos."""

from __future__ import annotations

from app.data import catalog
from app.schemas.comparison import Period
from app.services.comparison import build_comparison

# AXA Trésor (inicio 1995) y Amundi Short-Term (inicio 2018-03-23).
_AXA = "FR0000447823"
_AMUNDI = "LU1706854152"


def test_common_start_uses_latest_inception():
    catalog.clear_cache()
    result = build_comparison([_AXA, _AMUNDI], Period.common)
    assert len(result.series) == 2
    # El inicio común es la fecha de inicio más tardía (Amundi, 2018).
    assert result.resolved_from.year == 2018
    # Cada serie arranca rebasada a 0 %.
    for serie in result.series:
        assert abs(serie.points[0].value) < 1e-9
        assert serie.annualized is True  # periodo > 1 año => CAGR


def test_full_history_starts_per_fund():
    catalog.clear_cache()
    result = build_comparison([_AXA, _AMUNDI], Period.full)
    assert result.resolved_from is None
    axa = next(s for s in result.series if s.isin == _AXA)
    amundi = next(s for s in result.series if s.isin == _AMUNDI)
    assert axa.period_from.year == 1995
    assert amundi.period_from.year == 2018


def test_ytd_uses_period_return_not_cagr():
    catalog.clear_cache()
    result = build_comparison([_AXA], Period.ytd)
    serie = result.series[0]
    assert serie.annualized is False  # YTD < 1 año => rentabilidad de periodo
    assert serie.period_from.year == result.resolved_to.year


def test_unknown_isin_yields_no_series():
    catalog.clear_cache()
    result = build_comparison(["XX0000000000"], Period.common)
    assert result.series == []
