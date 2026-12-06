"""Tests de la importación de carteras (archivo .xlsx/.csv o celdas pegadas)."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.main import app
from app.schemas.funds import Fund
from app.services.portfolio_import import Cell, parse_portfolios

client = TestClient(app)

# Fondos del catálogo sintético (metadata_db._SEED_FUNDS).
WORLD = "IE00BYX5NX33"  # Fidelity MSCI World Index Fund EUR P Acc
EM = "IE0031786696"  # Vanguard Emerging Markets Stock Index Fund EUR Acc
GAMMA = "ES0140794001"  # Gamma Global A FI
GROUPAMA = "FR0000989626"  # Groupama Trésorerie IC


def _import(body: bytes | str):
    data = body.encode() if isinstance(body, str) else body
    return client.post("/api/portfolios/import", content=data)


def _tsv(rows: list[list[str]]) -> str:
    return "\n".join("\t".join(r) for r in rows)


def _messages(body: dict) -> list[str]:
    return [i["message"] for i in body["issues"]]


def test_xlsx_blocks_with_offset_subheader_and_percent_cells():
    wb = Workbook()
    ws = wb.active
    # Como el ejemplo: la tabla empieza en B2, nombres en celdas combinadas.
    ws["B2"], ws["D2"] = "Global", "Defensiva"
    ws.merge_cells("B2:C2")
    ws.merge_cells("D2:E2")
    ws["B3"], ws["C3"], ws["D3"], ws["E3"] = "Fondo", "Peso %", "Fondo", "Peso %"
    ws["B4"], ws["C4"] = WORLD, 60
    ws["B5"], ws["C5"] = f"Vanguard Emerging Markets Stock Index Fund EUR Acc - {EM}", 40
    ws["D4"], ws["E4"] = "groupama tresorerie ic", 0.75  # nombre sin tildes ni mayúsculas
    ws["D5"], ws["E5"] = GAMMA, 0.25
    ws["E4"].number_format = ws["E5"].number_format = "0%"
    buffer = io.BytesIO()
    wb.save(buffer)

    response = _import(buffer.getvalue())
    assert response.status_code == 200
    body = response.json()
    assert body["issues"] == []
    assert len(body["portfolios"]) == 5
    p1, p2 = body["portfolios"][:2]
    assert p1["name"] == "Global"
    assert [(h["fund"]["isin"], h["weight"]) for h in p1["holdings"]] == [(WORLD, 60), (EM, 40)]
    assert p2["name"] == "Defensiva"
    assert [(h["fund"]["isin"], h["weight"]) for h in p2["holdings"]] == [
        (GROUPAMA, 75),
        (GAMMA, 25),
    ]
    assert all(p["holdings"] == [] for p in body["portfolios"][2:])


def test_partial_fill_with_issues():
    text = _tsv(
        [
            ["Buena", "", "Mala", "", "Suma mal", ""],
            [WORLD, "50", "LU0000000000", "30", WORLD, "50"],
            [EM, "50,0", EM, "abc", EM, "40"],
            ["", "", WORLD, "40", "", ""],
            ["", "", WORLD, "", "", ""],
            ["", "", "", "10", "", ""],
        ]
    )
    body = _import(text).json()
    good, bad, wrong_sum = body["portfolios"][:3]

    assert [(h["fund"]["isin"], h["weight"]) for h in good["holdings"]] == [(WORLD, 50), (EM, 50)]

    # Fila 2: ISIN desconocido -> fondo vacío, peso conservado.
    assert bad["holdings"][0]["fund"] is None and bad["holdings"][0]["weight"] == 30
    # Fila 3: peso no numérico -> fondo relleno, peso vacío.
    assert bad["holdings"][1]["fund"]["isin"] == EM and bad["holdings"][1]["weight"] is None
    assert bad["holdings"][2]["fund"]["isin"] == WORLD
    # Fila 5: fondo repetido y sin peso.
    assert bad["holdings"][3]["fund"] is None and bad["holdings"][3]["weight"] is None
    # Fila 6: peso sin fondo.
    assert bad["holdings"][4]["fund"] is None and bad["holdings"][4]["weight"] == 10
    assert all(h["issue"] for i, h in enumerate(bad["holdings"]) if i != 2)

    # La cartera con pesos 50 + 40 se rellena entera, con aviso.
    assert [h["weight"] for h in wrong_sum["holdings"]] == [50, 40]

    messages = _messages(body)
    assert "Fila 2: el ISIN LU0000000000 no está en los fondos disponibles." in messages
    assert "Fila 3: el peso «abc» no es un número." in messages
    assert f"Fila 5: el fondo {WORLD} ya aparece en la fila 4; falta el peso." in messages
    assert "Fila 6: hay un peso sin fondo." in messages
    assert "Los pesos suman 90 % (deben sumar 100 %)." in messages
    assert not any(i["portfolio"] == "Buena" for i in body["issues"])


def test_unknown_name_suggests_funds():
    body = _import(_tsv([["C"], ["Fidelity World", "100"]])).json()
    (message,) = _messages(body)
    assert "no se encuentra el fondo «Fidelity World»" in message
    assert WORLD in message


def test_ambiguous_name_asks_for_isin():
    funds = [Fund(isin="AA0000000001", name="Mismo FI"), Fund(isin="AA0000000002", name="Mismo FI")]
    grid = [[Cell("C"), Cell()], [Cell("mismo fi"), Cell(100.0)]]
    result = parse_portfolios(grid, funds)
    assert result.portfolios[0].holdings[0].fund is None
    assert "usa el ISIN" in result.issues[0].message


def test_csv_semicolon_decimal_comma_fractions_and_bom():
    csv_text = "﻿Mi cartera;\n" + f"{WORLD};0,6\n{EM};0,4\n"
    body = _import(csv_text.encode("utf-8")).json()
    assert body["issues"] == []
    holdings = body["portfolios"][0]["holdings"]
    assert body["portfolios"][0]["name"] == "Mi cartera"
    assert [h["weight"] for h in holdings] == [60, 40]


def test_out_of_range_weight():
    body = _import(_tsv([["C", ""], [WORLD, "120 %"]])).json()
    assert body["portfolios"][0]["holdings"][0]["weight"] is None
    assert "Fila 2: el peso 120 % está fuera del rango 0-100." in _messages(body)


def test_example_placeholders_load_nothing():
    """El ejemplo con textos de relleno ("isin/ nombre fondo 1", "...") no carga fondos."""
    text = _tsv(
        [
            ["cartera 1", "", "cartera 2", ""],
            ["isin/ nombre fondo 1", "peso fondo 1 %", "", ""],
            ["...", "", "", ""],
        ]
    )
    body = _import(text).json()
    assert [p["name"] for p in body["portfolios"][:2]] == ["cartera 1", "cartera 2"]
    assert all(p["holdings"] == [] for p in body["portfolios"])
    assert len(body["issues"]) == 1 and "No se ha encontrado ningún fondo" in _messages(body)[0]


def test_more_than_five_portfolios():
    header, row = [], []
    for i in range(6):
        header += [f"C{i + 1}", ""]
        row += [WORLD, "100"]
    body = _import(_tsv([header, row])).json()
    assert len(body["portfolios"]) == 5
    assert "El archivo tiene 6 carteras: solo se cargan las 5 primeras." in _messages(body)


def test_unreadable_inputs():
    assert _import(b"").status_code == 400
    assert _import(b"\xd0\xcf\x11\xe0" + b"\0" * 100).status_code == 400
    assert _import(b"PK\x03\x04 roto").status_code == 400
    gsheet = _import('{"url": "https://docs.google.com/x", "doc_id": "abc"}')
    assert gsheet.status_code == 400 and ".gsheet" in gsheet.json()["detail"]
    assert _import(b"a" * 1_000_001).status_code == 413


def test_template_roundtrip():
    response = client.get("/api/portfolios/template")
    assert response.status_code == 200
    assert "plantilla_carteras.xlsx" in response.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(response.content))
    assert wb.sheetnames == ["Carteras", "Instrucciones"]

    body = _import(response.content).json()
    assert body["issues"] == []
    names = [p["name"] for p in body["portfolios"]]
    assert names == ["Indexada global", "Equilibrada", "Cartera 3", "Cartera 4", "Cartera 5"]
    for p in body["portfolios"][:2]:
        assert len(p["holdings"]) >= 2
        assert sum(h["weight"] for h in p["holdings"]) == 100
