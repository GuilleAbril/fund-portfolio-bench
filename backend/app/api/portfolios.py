"""Endpoint de comparación de carteras."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.comparison import PortfolioCompareRequest, PortfolioComparisonResponse
from app.services import portfolio

router = APIRouter(prefix="/api", tags=["portfolios"])


@router.post("/portfolios/compare", response_model=PortfolioComparisonResponse)
def compare_portfolios(
    request: PortfolioCompareRequest,
) -> PortfolioComparisonResponse:
    """Compara la rentabilidad de varias carteras en un periodo."""
    return portfolio.build_portfolio_comparison(
        request.portfolios,
        request.period,
        request.date_from,
        request.date_to,
        request.rebalance,
    )
