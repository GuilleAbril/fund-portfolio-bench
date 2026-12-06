"""Modelos Pydantic de fondos."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class Fund(BaseModel):
    """Metadatos de un fondo (tabla `funds` del SQLite de metadatos)."""

    isin: str
    name: str
    start_date: date | None = None  # primera fecha con datos
    end_date: date | None = None  # última fecha con datos
