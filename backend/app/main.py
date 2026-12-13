"""Aplicación FastAPI de Fund Portfolio Bench."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import comparison, funds, portfolios
from app.core.config import settings
from app.data import delta_reader, metadata_sync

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
    if delta_reader.is_gcs():
        delta_reader.preload()
    yield


app = FastAPI(title="Fund Portfolio Bench API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Comprime respuestas grandes: el catálogo completo (~400 KB de JSON) y el JS del
# frontend (~640 KB) bajan a ~1/4; menos tiempo de descarga y menos tráfico de salida.
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Comprobación de estado del servicio."""
    return {"status": "ok"}


app.include_router(funds.router)
app.include_router(comparison.router)
app.include_router(portfolios.router)


def mount_frontend(target: FastAPI, dist: str) -> bool:
    """Sirve el frontend compilado en `/` si ``dist`` es una carpeta con index.html.

    Se monta después de los routers, así que `/api/...` y `/health` tienen
    prioridad. El frontend no usa rutas de cliente: basta con servir index.html.
    """
    if not dist:
        return False
    path = Path(dist)
    if not (path / "index.html").is_file():
        log.warning("FPB_FRONTEND_DIST=%s no contiene index.html: solo se sirve la API", dist)
        return False
    target.mount("/", StaticFiles(directory=path, html=True), name="frontend")
    return True


mount_frontend(app, settings.frontend_dist)
