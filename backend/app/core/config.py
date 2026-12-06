"""Configuración de la aplicación.

Los valores se leen de variables de entorno (prefijo ``FPB_``) o de un
archivo ``.env`` en el directorio ``backend/``.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="FPB_",
        extra="ignore",
    )

    # Tabla Delta de cotizaciones (`funds_total_return`): columnas isin, date,
    # total_return; particionada por isin. Ruta local (carpeta `data/`) o URI
    # gs:// en GCP.
    delta_table_path: str = "data/funds_total_return"

    # SQLite de metadatos de fondos (tabla `funds`). Ruta local o URI gs://.
    metadata_db_path: str = "data/metadata_funds.db"

    # Solo si metadata_db_path es gs://: copia local del .db (vacío => directorio
    # temporal del sistema) y cada cuántos segundos se comprueba si ha cambiado
    # en GCS (una llamada de metadatos; solo se descarga si cambió).
    metadata_local_cache: str = ""
    metadata_refresh_seconds: float = 300.0

    # Si es True, genera datos sintéticos en local cuando faltan la tabla Delta
    # o el SQLite. Permite ejecutar y testear sin GCP. No afecta a rutas gs://.
    seed_synthetic: bool = True

    # Credenciales GCS (solo si delta_table_path es una URI gs://). Vacío => ADC.
    gcp_credentials_path: str = ""

    # --- Parámetros de cálculo de métricas ---
    trading_days_per_year: int = 252
    risk_free_rate: float = 0.0

    # --- Caché ---
    cache_ttl_seconds: float = 900.0

    # --- API ---
    cors_origins: list[str] = ["http://localhost:5173"]

    # Carpeta con el frontend compilado (`npm run build` -> frontend/dist). Si se
    # indica, el backend lo sirve en `/` (una sola URL; así va en el contenedor de
    # Cloud Run). Vacío => solo API (en desarrollo el frontend lo sirve Vite).
    frontend_dist: str = ""


settings = Settings()
