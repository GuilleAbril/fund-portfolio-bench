"""Aplicación FastAPI de Fund Portfolio Bench."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import comparison, funds, portfolios
from app.core.config import settings
from app.data import metadata_sync

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Con metadatos en gs://, descarga el SQLite al arrancar para que la primera
    # petición no pague la descarga. Si falla, se reintenta en la primera consulta.
    if metadata_sync.is_gcs():
        try:
            metadata_sync.resolve_db_path()
        except Exception:
            log.exception("No se pudo descargar el SQLite de metadatos al arrancar")
    yield


app = FastAPI(title="Fund Portfolio Bench API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Comprobación de estado del servicio."""
    return {"status": "ok"}


app.include_router(funds.router)
app.include_router(comparison.router)
app.include_router(portfolios.router)
