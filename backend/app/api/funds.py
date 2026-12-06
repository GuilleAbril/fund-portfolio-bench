"""Endpoints del catálogo de fondos."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.data import catalog
from app.schemas.funds import Fund

router = APIRouter(prefix="/api", tags=["funds"])


@router.get("/funds", response_model=list[Fund])
def list_funds() -> list[Fund]:
    """Catálogo completo de fondos (pestaña 'Fondos Disponibles')."""
    return catalog.get_funds()


@router.get("/funds/featured", response_model=list[Fund])
def featured_funds(limit: int = Query(25, ge=1, le=100)) -> list[Fund]:
    """Fondos destacados por categoría (vista por defecto de 'Fondos Disponibles')."""
    return catalog.get_featured_funds(limit)


@router.get("/funds/search", response_model=list[Fund])
def search_funds(
    q: str = Query("", description="Texto a buscar en ISIN o nombre"),
    limit: int = Query(20, ge=1, le=100),
) -> list[Fund]:
    """Autocompletado: fondos cuyo ISIN o nombre contienen ``q``."""
    return catalog.search_funds(q, limit)
