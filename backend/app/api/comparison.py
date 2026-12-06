"""Endpoint de comparación de fondos."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.comparison import CompareRequest, ComparisonResponse
from app.services import comparison

router = APIRouter(prefix="/api", tags=["comparison"])


@router.post("/compare", response_model=ComparisonResponse)
def compare_funds(request: CompareRequest) -> ComparisonResponse:
    """Compara la rentabilidad acumulada de varios fondos en un periodo."""
    return comparison.build_comparison(
        request.isins, request.period, request.date_from, request.date_to
    )
