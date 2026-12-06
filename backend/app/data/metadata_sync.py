"""Ruta local del SQLite de metadatos, también cuando vive en GCS.

SQLite solo puede abrir ficheros locales; GCS es almacenamiento de objetos
(se sube/baja el objeto entero, sin bloqueos). Por eso, si
``FPB_METADATA_DB_PATH`` es una URI ``gs://``:

1. La primera vez (al arrancar, ver ``main.py``) se descarga el ``.db`` a
   ``FPB_METADATA_LOCAL_CACHE`` (por defecto, el directorio temporal; en Cloud
   Run es memoria de la instancia).
2. Como mucho cada ``FPB_METADATA_REFRESH_SECONDS`` se consulta solo la
   ``generation`` del objeto (una llamada de metadatos, sin descargar nada) y se
   vuelve a bajar únicamente si ha cambiado.
3. Si GCS falla y ya hay copia local, se sigue sirviendo la copia.

Las consultas son SQLite en proceso: no hay latencia de red por petición. El
único escritor es quien genera los datos; el backend solo lee.
"""

from __future__ import annotations

import functools
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_state: dict[str, float | int | None] = {"generation": None, "checked_at": 0.0}


def is_gcs() -> bool:
    return settings.metadata_db_path.startswith("gs://")


def local_cache_path() -> Path:
    if settings.metadata_local_cache:
        return Path(settings.metadata_local_cache)
    return Path(tempfile.gettempdir()) / "fpb_metadata_funds.db"


def _split_gs(uri: str) -> tuple[str, str]:
    bucket, _, name = uri.removeprefix("gs://").partition("/")
    if not bucket or not name:
        raise ValueError(f"URI gs:// inválida: {uri}")
    return bucket, name


@functools.cache
def _client():
    from google.cloud import storage

    if settings.gcp_credentials_path:
        return storage.Client.from_service_account_json(settings.gcp_credentials_path)
    return storage.Client()  # Application Default Credentials (en Cloud Run, la SA del servicio)


def _blob():
    bucket, name = _split_gs(settings.metadata_db_path)
    return _client().bucket(bucket).blob(name)


def resolve_db_path() -> Path:
    """Ruta local que hay que abrir con ``sqlite3`` (descargando de GCS si toca)."""
    if not is_gcs():
        return Path(settings.metadata_db_path)

    local = local_cache_path()
    now = time.monotonic()
    with _lock:
        have_copy = local.exists() and _state["generation"] is not None
        if have_copy and now - float(_state["checked_at"] or 0) < settings.metadata_refresh_seconds:
            return local
        try:
            blob = _blob()
            blob.reload()  # solo metadatos (generation)
            if blob.generation != _state["generation"] or not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                tmp = local.with_name(local.name + ".download")
                blob.download_to_filename(str(tmp), if_generation_match=blob.generation)
                os.replace(tmp, local)  # atómico: nunca se abre un fichero a medias
                log.info(
                    "Metadatos descargados de %s (generation %s)",
                    settings.metadata_db_path, blob.generation,
                )
                _state["generation"] = blob.generation
            _state["checked_at"] = now
        except Exception:
            if not have_copy:
                raise
            log.exception("No se pudo refrescar el SQLite de GCS; se usa la copia local")
            _state["checked_at"] = now  # no reintentar en cada petición
    return local


def reset() -> None:
    """Olvida el estado de sincronización (tests)."""
    with _lock:
        _state["generation"] = None
        _state["checked_at"] = 0.0
