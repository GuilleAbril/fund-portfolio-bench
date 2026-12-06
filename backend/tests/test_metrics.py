"""Tests del servicio de métricas con series NAV deterministas."""

from __future__ import annotations

import math

import polars as pl

from app.services.metrics import (
    compute_returns,
    drawdown_series,
    metrics_table,
    rebased,
)


def test_total_return(make_nav):
    m = metrics_table(make_nav("F1", [100, 110]), periods_per_year=252)
    assert m.height == 1
    assert math.isclose(m["total_return"][0], 0.10, rel_tol=1e-9)


def test_max_drawdown(make_nav):
    # 100 -> 120 -> 90 -> 110: caída máxima desde el pico de 120 hasta 90.
    m = metrics_table(make_nav("F1", [100, 120, 90, 110]), periods_per_year=252)
    assert math.isclose(m["max_drawdown"][0], 90 / 120 - 1, rel_tol=1e-9)


def test_constant_series_has_no_risk(make_nav):
    row = metrics_table(make_nav("F1", [100] * 10), periods_per_year=252).row(0, named=True)
    assert math.isclose(row["total_return"], 0.0, abs_tol=1e-12)
    assert math.isclose(row["ann_volatility"], 0.0, abs_tol=1e-12)
    assert math.isclose(row["max_drawdown"], 0.0, abs_tol=1e-12)
    assert row["sharpe"] is None
    assert row["sortino"] is None


def test_cagr_doubling_in_one_year(make_nav):
    # Serie geométrica que duplica su valor en 252 periodos de retorno.
    navs = [100 * 2 ** (i / 252) for i in range(253)]
    row = metrics_table(make_nav("F1", navs), periods_per_year=252).row(0, named=True)
    assert math.isclose(row["total_return"], 1.0, rel_tol=1e-9)
    assert math.isclose(row["cagr"], 1.0, rel_tol=1e-6)


def test_metrics_one_row_per_fund(make_nav):
    a = make_nav("AAA", [100, 110, 120])
    b = make_nav("BBB", [100, 90, 95])
    m = metrics_table(pl.concat([a, b]), periods_per_year=252)
    assert m.height == 2
    assert set(m["isin"].to_list()) == {"AAA", "BBB"}


def test_sharpe_positive_for_uptrend(make_nav):
    navs = [100, 101, 103, 102, 105, 108, 107, 110]
    m = metrics_table(make_nav("F1", navs), periods_per_year=252)
    assert m["sharpe"][0] is not None
    assert m["sharpe"][0] > 0


def test_compute_returns(make_nav):
    rets = compute_returns(make_nav("F1", [100, 110, 99]))["return"].to_list()
    assert rets[0] is None
    assert math.isclose(rets[1], 0.10, rel_tol=1e-9)
    assert math.isclose(rets[2], -0.10, rel_tol=1e-9)


def test_rebased_starts_at_base(make_nav):
    r = rebased(make_nav("F1", [50, 75, 100]), base=100.0)
    assert math.isclose(r["rebased"][0], 100.0, rel_tol=1e-9)
    assert math.isclose(r["rebased"][2], 200.0, rel_tol=1e-9)


def test_drawdown_series(make_nav):
    dd = drawdown_series(make_nav("F1", [100, 120, 90]))["drawdown"].to_list()
    assert math.isclose(dd[0], 0.0, abs_tol=1e-12)
    assert math.isclose(dd[1], 0.0, abs_tol=1e-12)
    assert math.isclose(dd[2], 90 / 120 - 1, rel_tol=1e-9)
