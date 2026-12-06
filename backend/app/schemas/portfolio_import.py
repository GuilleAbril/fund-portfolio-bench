"""Modelos Pydantic de la importación de carteras desde Excel/CSV o texto pegado."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.funds import Fund


class ImportedHolding(BaseModel):
    """Una fila de la cartera. Lo que no se ha podido leer va a ``None``."""

    fund: Fund | None  # None: fondo no encontrado, ambiguo, repetido o vacío
    weight: float | None  # peso en %; None: vacío o no válido
    issue: str | None = None  # problema de esta fila (también va en ``issues``)


class ImportedPortfolio(BaseModel):
    name: str
    holdings: list[ImportedHolding]  # vacía => la cartera queda sin rellenar


class ImportIssue(BaseModel):
    portfolio: str | None  # None => problema general del archivo
    message: str


class PortfolioImportResponse(BaseModel):
    portfolios: list[ImportedPortfolio]  # siempre MAX_PORTFOLIOS, por posición
    issues: list[ImportIssue]
