"""Tests de la capa de datos: metadatos SQLite y tabla Delta de cotizaciones."""

from __future__ import annotations

import shutil

from app.core.config import settings
from app.data import catalog, delta_reader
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


def test_delta_table_is_opened_once(monkeypatch):
    catalog.clear_cache()
    opened = []
    real = delta_reader.DeltaTable

    def _open(*args, **kwargs):
        opened.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(delta_reader, "DeltaTable", _open)
    isins = [f.isin for f in catalog.get_funds()[:2]]
    for isin in isins:
        assert delta_reader.read_total_returns([isin]).height > 0
    assert len(opened) == 1


def test_open_table_picks_up_new_versions(monkeypatch, tmp_path, make_nav):
    path = str(tmp_path / "delta")
    monkeypatch.setattr(settings, "delta_table_path", path)
    monkeypatch.setattr(delta_reader, "REFRESH_SECONDS", 0.0)
    options = {"partition_by": ["isin"]}
    make_nav("AAA", [1.0, 2.0]).write_delta(path, delta_write_options=options)
    assert delta_reader.read_total_returns(["AAA", "BBB"]).height == 2

    make_nav("BBB", [1.0, 2.0, 3.0]).write_delta(path, mode="append")
    assert delta_reader.read_total_returns(["AAA", "BBB"]).height == 5


def test_read_recovers_when_open_table_is_stale(monkeypatch, tmp_path, make_nav):
    """Datos resubidos desde cero: la tabla abierta apunta a ficheros borrados."""
    path = tmp_path / "delta"
    monkeypatch.setattr(settings, "delta_table_path", str(path))
    options = {"partition_by": ["isin"]}
    make_nav("AAA", [1.0, 2.0]).write_delta(str(path), delta_write_options=options)
    assert delta_reader.read_total_returns(["AAA"]).height == 2

    shutil.rmtree(path)
    make_nav("AAA", [1.0, 2.0, 3.0]).write_delta(str(path), delta_write_options=options)
    assert delta_reader.read_total_returns(["AAA"]).height == 3
