"""Endpoints de carteras: comparación, importación desde archivo y plantilla."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.data import catalog
from app.schemas.comparison import PortfolioCompareRequest, PortfolioComparisonResponse
from app.schemas.portfolio_import import PortfolioImportResponse
from app.services import portfolio, portfolio_import

router = APIRouter(prefix="/api", tags=["portfolios"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


async def _read_body(request: Request) -> bytes:
    """Cuerpo de la petición, cortando si supera ``MAX_BYTES``."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > portfolio_import.MAX_BYTES:
            raise HTTPException(413, "El archivo es demasiado grande (máximo 1 MB).")
        chunks.append(chunk)
    return b"".join(chunks)


def _import(data: bytes) -> PortfolioImportResponse:
    try:
        grid = portfolio_import.read_grid(data)
    except portfolio_import.ImportFileError as exc:
        raise HTTPException(400, str(exc)) from exc
    return portfolio_import.parse_portfolios(grid, catalog.get_funds())


@router.post("/portfolios/import", response_model=PortfolioImportResponse)
async def import_portfolios(request: Request) -> PortfolioImportResponse:
    """Lee carteras de un .xlsx, un .csv o celdas pegadas (texto con tabuladores).

    El cuerpo es el contenido tal cual (sin multipart); el formato se detecta por
    los primeros bytes. Devuelve siempre las 5 carteras (vacías si no hay datos)
    y la lista de problemas encontrados.
    """
    data = await _read_body(request)
    return await run_in_threadpool(_import, data)


@router.get("/portfolios/template")
def portfolio_template() -> Response:
    """Plantilla .xlsx para importar carteras, con fondos de ejemplo del catálogo."""
    funds = catalog.get_funds()
    examples = catalog.get_featured_funds(4)
    if len(examples) < 4:
        known = {f.isin for f in examples}
        examples += [f for f in funds if f.isin not in known][: 4 - len(examples)]
    content = portfolio_import.build_template(examples, funds)
    return Response(
        content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="plantilla_carteras.xlsx"'},
    )
