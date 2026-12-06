# Imagen única para Cloud Run: el backend FastAPI sirve la API (/api, /health)
# y el frontend compilado (/). Se construye desde la raíz del repo:
#   docker build -t fund-portfolio-bench .
#   gcloud run deploy ... --source .     (ver DEPLOY.md)

# --- 1. Frontend: npm run build -> /frontend/dist ---------------------------
FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- 2. Backend + frontend estático -----------------------------------------
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app
# Dependencias primero (capa cacheada mientras no cambie uv.lock).
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/app ./app
COPY --from=frontend /frontend/dist ./static

# En el contenedor no se generan datos sintéticos: las rutas de datos
# (FPB_DELTA_TABLE_PATH, FPB_METADATA_DB_PATH, normalmente gs://) se pasan al desplegar.
ENV PATH="/app/.venv/bin:$PATH" \
    FPB_FRONTEND_DIST=/app/static \
    FPB_SEED_SYNTHETIC=false

RUN useradd --system --no-create-home app
USER app

# Cloud Run indica el puerto en $PORT (8080 por defecto).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
