"""Tests de los endpoints HTTP."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_list_funds():
    response = client.get("/api/funds")
    assert response.status_code == 200
    funds = response.json()
    assert len(funds) >= 20
    assert set(funds[0]) == {"isin", "name", "start_date", "end_date"}


def test_large_responses_are_gzipped():
    response = client.get("/api/funds", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers.get("content-encoding") == "gzip"
    assert len(response.json()) > 0  # httpx descomprime


def test_search_funds():
    response = client.get("/api/funds/search", params={"q": "Fidelity"})
    assert response.status_code == 200
    assert all("Fidelity" in f["name"] for f in response.json())


def test_featured_funds():
    response = client.get("/api/funds/featured")
    assert response.status_code == 200
    featured = response.json()
    assert 0 < len(featured) <= 25
    catalog_isins = {f["isin"] for f in client.get("/api/funds").json()}
    isins = [f["isin"] for f in featured]
    assert len(set(isins)) == len(isins)
    assert set(isins) <= catalog_isins


def test_select_featured_round_robin():
    from app.data.featured import FEATURED_BY_CATEGORY, select_featured
    from app.schemas.funds import Fund

    all_isins = [i for isins in FEATURED_BY_CATEGORY.values() for i in isins]
    available = {i: Fund(isin=i, name=i) for i in all_isins}
    selected = select_featured(available, limit=len(FEATURED_BY_CATEGORY))
    # Con tantos huecos como categorías, sale el primero de cada una.
    assert [f.isin for f in selected] == [
        isins[0] for isins in FEATURED_BY_CATEGORY.values()
    ]
    assert len(select_featured(available, limit=25)) == 25
    assert select_featured({}, limit=25) == []


def test_compare_funds():
    response = client.post(
        "/api/compare",
        json={"isins": ["FR0000447823", "LU1706854152"], "period": "inicio_comun"},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["series"]) == 2
    assert body["series"][0]["points"]


def test_compare_portfolios():
    response = client.post(
        "/api/portfolios/compare",
        json={
            "portfolios": [
                {
                    "name": "Cartera 1",
                    "holdings": [
                        {"isin": "FR0000447823", "weight": 70},
                        {"isin": "LU1706854152", "weight": 30},
                    ],
                }
            ],
            "period": "inicio_comun",
            "rebalance": "anual",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["series"]) == 1
    assert body["rebalance"] == "anual"
