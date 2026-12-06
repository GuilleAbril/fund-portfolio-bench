"""Tests de la capa de datos: metadatos SQLite y tabla Delta de cotizaciones."""

from __future__ import annotations

from app.data import catalog
from app.services.metrics import metrics_table


def test_metadata_catalog_not_empty():
    funds = catalog.get_funds()
    assert len(funds) >= 20
    assert all(f.isin and f.name for f in funds)


def test_search_by_name():
    results = catalog.search_funds("Amundi")
    assert any("Amundi" in f.name for f in results)


def test_search_by_isin():
    results = catalog.search_funds("FR0000447823")
    assert any(f.isin == "FR0000447823" for f in results)


def test_search_empty_query_returns_catalog():
    assert len(catalog.search_funds("", limit=5)) == 5


def test_total_returns_have_expected_schema():
    catalog.clear_cache()
    data = catalog.get_total_returns(["FR0000447823"])
    assert data.columns == ["isin", "date", "total_return"]
    assert data.height > 0


def test_total_returns_start_at_fund_start_date():
    catalog.clear_cache()
    data = catalog.get_total_returns(["FR0000447823"])  # AXA Trésor, 1995
    assert data["date"].min().year == 1995


def test_total_returns_are_deterministic():
    catalog.clear_cache()
    first = catalog.get_total_returns(["LU1706854152"])
    catalog.clear_cache()
    second = catalog.get_total_returns(["LU1706854152"])
    assert first.equals(second)


def test_total_returns_feed_metrics():
    catalog.clear_cache()
    isins = [f.isin for f in catalog.get_funds()[:3]]
    metrics = metrics_table(catalog.get_total_returns(isins))
    assert metrics.height == 3
