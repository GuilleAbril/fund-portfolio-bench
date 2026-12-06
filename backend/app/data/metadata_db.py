"""Acceso a la base de datos SQLite de metadatos de fondos.

Tabla ``funds``: ``isin``, ``name``, ``start_date``, ``end_date`` (primera y
última fecha con datos en la Delta). Es la única tabla del SQLite que usa la
web; si el fichero trae otras tablas, se ignoran. El
backend solo lee: la conexión se abre en modo ``ro`` (salvo la siembra sintética).

``FPB_METADATA_DB_PATH`` puede ser una ruta local o una URI ``gs://``; en el
segundo caso ``metadata_sync`` mantiene una copia local actualizada (SQLite no
abre ficheros remotos). En local y modo sintético, si el archivo no existe se
siembra con un catálogo de fondos de ejemplo.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from app.core.config import settings
from app.data import metadata_sync
from app.schemas.funds import Fund

# Catálogo sintético: (isin, name, start_date). Reproduce fondos reales de
# ejemplo para que la demo se parezca a la aplicación de referencia.
_SEED_FUNDS: list[tuple[str, str, str]] = [
    ("ES0175835000", "Santander Gestión Global Crecimiento S FI", "2010-07-20"),
    ("ES0113605002", "Santander Gestión Global Equilibrado S FI", "2010-07-20"),
    ("ES0174980005", "Santander PB Strategic Bond M FI", "2018-04-20"),
    ("ES0133562035", "Santander PB Target 2027 3 FI", "2006-03-06"),
    ("ES0172273007", "Quality Inversión Conservadora FI", "2007-10-08"),
    ("ES0128520006", "Renta 4 Renta Fija 6 Meses FI", "2009-09-17"),
    ("FR0000989626", "Groupama Trésorerie IC", "1991-12-17"),
    ("LU0034353002", "DWS Floating Rate Notes LC", "1991-07-15"),
    ("ES0173319031", "Renta 4 Renta Fija Euro I FI", "1999-09-17"),
    ("IE00BNG2T811", "Neuberger Berman Short Duration Euro Bond Fund EUR A Acc", "2021-06-10"),
    ("ES0112618006", "B&H Deuda FI", "2020-02-14"),
    ("LU1694789451", "DNCA Invest Alpha Bonds A EUR", "2017-12-14"),
    ("ES0140794001", "Gamma Global A FI", "2021-04-26"),
    ("LU0840158819", "Storm Fund II - Storm Bond Fund RC EUR", "2013-10-17"),
    ("IE00BYX5NX33", "Fidelity MSCI World Index Fund EUR P Acc", "2018-03-20"),
    ("IE0031786696", "Vanguard Emerging Markets Stock Index Fund EUR Acc", "2014-02-27"),
    ("IE00BYX5MX67", "Fidelity S&P 500 Index Fund EUR P Acc", "2018-03-20"),
    ("IE00BYX5MD61", "Fidelity MSCI Europe Index Fund EUR P Acc", "2018-03-20"),
    ("IE00BYX5P602", "Fidelity MSCI World Index Fund EUR P Acc (Hedged)", "2018-03-20"),
    ("FR0000991390", "La Française Trésorerie ISR R", "1989-12-29"),
    ("FR0000447823", "AXA Trésor Court Terme C", "1995-02-03"),
    ("LU0080237943", "DWS Euro Ultra Short Fixed Income Fund NC", "1997-05-12"),
    ("FR0013346079", "Groupama Ultra Short Term NC", "2019-01-18"),
    ("ES0138922036", "Gesconsult Corto Plazo FI", "1991-06-03"),
    ("LU1706854152", "Amundi S.F. - Diversified Short-Term Bond Select A EUR ND", "2018-03-23"),
    ("FR0010149120", "Carmignac Sécurité AW EUR Acc", "1989-12-29"),
    ("ES0175414012", "Dunas Valor Equilibrado R FI", "2018-02-07"),
    ("LU1112771503", "Helium Fund - Helium Selection B-EUR", "2014-09-26"),
]
_SELECT = "SELECT isin, name, start_date, end_date FROM funds"


def _last_weekday(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _seed(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS funds ("
            "isin TEXT PRIMARY KEY, name TEXT NOT NULL, start_date TEXT NOT NULL, "
            "end_date TEXT NOT NULL)"
        )
        # Las series sintéticas llegan hasta hoy (último día hábil).
        end = _last_weekday(date.today()).isoformat()
        conn.executemany(
            "INSERT OR IGNORE INTO funds (isin, name, start_date, end_date) "
            "VALUES (?, ?, ?, ?)",
            [(isin, name, start, end) for isin, name, start in _SEED_FUNDS],
        )
        conn.commit()
    finally:
        conn.close()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    """Conexión de solo lectura (``mode=ro``) que se cierra siempre al salir.

    (``with sqlite3.connect(...)`` solo hace commit, no cierra: en Windows el
    fichero quedaría bloqueado y no se podría reemplazar la copia de GCS.)
    """
    path = metadata_sync.resolve_db_path()
    if not path.exists():
        if settings.seed_synthetic and not metadata_sync.is_gcs():
            _seed(path)
        else:
            raise RuntimeError(
                f"No existe la BD de metadatos en '{path}'. Coloca el archivo "
                "metadata_funds.db o activa FPB_SEED_SYNTHETIC."
            )
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        conn.row_factory = sqlite3.Row
        yield conn
    finally:
        conn.close()


def _to_fund(row: sqlite3.Row) -> Fund:
    start, end = row["start_date"], row["end_date"]
    return Fund(
        isin=row["isin"],
        name=row["name"],
        start_date=date.fromisoformat(start) if start else None,
        end_date=date.fromisoformat(end) if end else None,
    )


def list_funds() -> list[Fund]:
    """Catálogo completo, ordenado por nombre."""
    with _connect() as conn:
        rows = conn.execute(f"{_SELECT} ORDER BY name").fetchall()
    return [_to_fund(r) for r in rows]


def search_funds(query: str, limit: int = 20) -> list[Fund]:
    """Fondos cuyo ISIN o nombre contienen ``query`` (para autocompletado)."""
    pattern = f"%{query.strip()}%"
    with _connect() as conn:
        rows = conn.execute(
            f"{_SELECT} WHERE isin LIKE ? OR name LIKE ? ORDER BY name LIMIT ?",
            (pattern, pattern, limit),
        ).fetchall()
    return [_to_fund(r) for r in rows]


def get_funds(isins: list[str]) -> list[Fund]:
    """Metadatos de un conjunto concreto de ISINs."""
    if not isins:
        return []
    placeholders = ",".join("?" * len(isins))
    with _connect() as conn:
        rows = conn.execute(
            f"{_SELECT} WHERE isin IN ({placeholders})", list(isins)
        ).fetchall()
    return [_to_fund(r) for r in rows]
