---
description: Arranca el servidor FastAPI en modo desarrollo
---

Arranca el backend ejecutando, desde el directorio `backend/`:

`uv run uvicorn app.main:app --reload --port 8000`

La API queda en http://localhost:8000 y la documentación interactiva en
http://localhost:8000/docs. Si faltan dependencias, ejecuta antes `uv sync`.

Por defecto lee `backend/data/` (muestra de 50 fondos reales; sintéticos si no
existe). Si el usuario pide la carga completa, arráncalo con:
`FPB_DELTA_TABLE_PATH=../../fund-portfolio-bench-data/funds_total_return`,
`FPB_METADATA_DB_PATH=../../fund-portfolio-bench-data/metadata_funds.db` y
`FPB_SEED_SYNTHETIC=false` (rutas relativas a `backend/`).
