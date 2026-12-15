# Fund Portfolio Bench

Aplicación web para **comparar fondos de inversión y carteras de fondos**
(rentabilidad, CAGR, métricas y simulación de carteras con rebalanceo).

| Capa     | Stack |
| -------- | ----- |
| Backend  | Python 3.12 + [uv], FastAPI, Polars, deltalake (delta-rs) |
| Frontend | Vite + React + TypeScript, React Query, Recharts |
| Datos    | Tabla **Delta** de cotizaciones + **SQLite** de metadatos, en local o en GCS (`gs://`) |

## Modelo de datos que espera el backend

El backend solo **lee** dos ficheros, en local o en GCS (`gs://`). Cualquier
proceso que los escriba con este esquema sirve como fuente de datos; sin ellos,
la app genera datos sintéticos (§3.1).

```
funds_total_return/ (Delta)  ─┐
                              ├──lee──►  backend (API)  ──►  frontend (web)
metadata_funds.db (SQLite)   ─┘
   local: backend/data/  ·  GCP: gs://<bucket>/
```

**Tabla Delta `funds_total_return`** (cotizaciones), particionada por `isin`:

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `isin` | string | ISIN del fondo (partición: el backend solo lee las de los fondos pedidos) |
| `date` | date | Día con valor (solo días hábiles; una fila por `isin` y fecha) |
| `total_return` | float64 | **Índice de rentabilidad total** (nivel, dividendos reinvertidos), no un retorno diario |

**SQLite `metadata_funds.db`**, tabla `funds` (catálogo):

| Columna | Tipo | Descripción |
| --- | --- | --- |
| `isin` | TEXT PK | ISIN |
| `name` | TEXT NOT NULL | Nombre para mostrar |
| `start_date` | TEXT NOT NULL | Primera fecha del fondo en la Delta (`YYYY-MM-DD`) |
| `end_date` | TEXT NOT NULL | Última fecha del fondo en la Delta (`YYYY-MM-DD`) |

Es la única tabla que lee la app, en modo solo lectura; si el fichero trae otras
tablas, se ignoran. Los datos no se versionan (`backend/data/` está en
`.gitignore`).

---

## 1. Instalación

Requisitos: [uv] y Node 18+.

```powershell
cd backend
uv sync            # crea backend/.venv (Python 3.12)
cd ..\frontend
npm install
```

En VS Code, el intérprete de Python está fijado en `.vscode/settings.json` a
`backend/.venv`. Si la terminal activa otro entorno: `Ctrl+Shift+P` →
*Python: Select Interpreter* → `backend\.venv\Scripts\python.exe`.

## 2. Arrancar en local

Dos terminales:

```powershell
# Terminal 1: API en http://localhost:8000 (docs interactivas en /docs)
cd backend
uv run uvicorn app.main:app --reload --port 8000

# Terminal 2: web en http://localhost:5173 (hace proxy de /api al puerto 8000)
cd frontend
npm run dev
```

## 3. Con qué datos trabaja (variables de entorno)

La configuración se lee de variables de entorno con prefijo `FPB_` o de
`backend/.env` (copia [backend/.env.example](backend/.env.example)).

### 3.1 `backend/data/` (por defecto): datos locales o sintéticos

Sin configurar nada, usa `backend/data/`. Si allí hay una tabla Delta y un
SQLite con el esquema de arriba, los usa (en desarrollo, una muestra de 50
fondos reales). Si faltan (p. ej. en un clon nuevo), **genera datos sintéticos**
deterministas (`FPB_SEED_SYNTHETIC=true`): sirven para desarrollar y testear
sin red ni GCP. Para regenerarlos, borra `backend/data/` y arranca de nuevo.

### 3.2 Otra carpeta de datos (local)

Apunta a cualquier carpeta con los dos ficheros (PowerShell, desde `backend/`;
la ruta es un ejemplo):

```powershell
$env:FPB_DELTA_TABLE_PATH = "../../fund-portfolio-bench-data/funds_total_return"
$env:FPB_METADATA_DB_PATH = "../../fund-portfolio-bench-data/metadata_funds.db"
$env:FPB_SEED_SYNTHETIC = "false"
uv run uvicorn app.main:app --reload --port 8000
```

Las variables solo duran en esa terminal. Para dejarlo fijo, ponlas en
`backend/.env` (sin el `$env:`). Si los datos cambian, reinicia el backend
(las cotizaciones se cachean `FPB_CACHE_TTL_SECONDS`, 15 min).

### 3.3 Datos en GCS (como en Cloud Run)

```powershell
$env:FPB_DELTA_TABLE_PATH = "gs://<bucket>/funds_total_return"
$env:FPB_METADATA_DB_PATH = "gs://<bucket>/metadata_funds.db"
$env:FPB_SEED_SYNTHETIC = "false"
# Credenciales: o bien una service account...
$env:FPB_GCP_CREDENTIALS_PATH = "C:/ruta/service-account.json"
# ...o bien vacío y Application Default Credentials: gcloud auth application-default login
```

- La **tabla Delta** se lee directamente de GCS (delta-rs), solo las
  particiones de los ISIN pedidos.
- El **SQLite** no se puede abrir en remoto (SQLite solo abre ficheros
  locales; GCS sube/baja objetos enteros). El backend
  ([app/data/metadata_sync.py](backend/app/data/metadata_sync.py)) lo
  **descarga al arrancar** a una copia local (`FPB_METADATA_LOCAL_CACHE`, por
  defecto el directorio temporal; en Cloud Run es memoria de la instancia).
  Cada `FPB_METADATA_REFRESH_SECONDS` (300 s) comprueba solo la *generation*
  del objeto y lo vuelve a bajar únicamente si ha cambiado. Si
  GCS falla, sigue con la copia que tiene.
- Coste ≈ 0 y las consultas son locales (microsegundos). Pesa ~1,6 MB con
  ~3300 fondos, así que la descarga solo añade decenas o pocos cientos de ms al
  arranque en frío.

### 3.4 Todas las variables

| Variable | Por defecto | Qué es |
| --- | --- | --- |
| `FPB_DELTA_TABLE_PATH` | `data/funds_total_return` | Tabla Delta de cotizaciones (local o `gs://`) |
| `FPB_METADATA_DB_PATH` | `data/metadata_funds.db` | SQLite de metadatos (local o `gs://`) |
| `FPB_SEED_SYNTHETIC` | `true` | Generar datos sintéticos en local si faltan |
| `FPB_GCP_CREDENTIALS_PATH` | vacío (ADC) | JSON de service account para `gs://` |
| `FPB_METADATA_LOCAL_CACHE` | temporal del sistema | Copia local del SQLite cuando es `gs://` |
| `FPB_METADATA_REFRESH_SECONDS` | `300` | Cada cuánto se comprueba si el SQLite de GCS cambió |
| `FPB_TRADING_DAYS_PER_YEAR` | `252` | Anualización de métricas |
| `FPB_RISK_FREE_RATE` | `0.0` | Tipo libre de riesgo (Sharpe) |
| `FPB_CACHE_TTL_SECONDS` | `900` | Caché en memoria de cotizaciones |
| `FPB_CORS_ORIGINS` | `["http://localhost:5173"]` | Orígenes permitidos |
| `FPB_FRONTEND_DIST` | vacío | Carpeta del frontend compilado; si se indica, el backend lo sirve en `/` (en el contenedor: `/app/static`) |

## 4. Uso de la web

- **Comparar Fondos**: elige fondos y periodo (histórico completo, inicio
  común, YTD, 1/3/5 años o fechas a medida). La leyenda muestra el CAGR (si
  el periodo es ≥ 1 año) o la rentabilidad del periodo.
- **Fondos Disponibles**: catálogo (tabla `funds`). Por defecto muestra 25
  fondos destacados (un poco de cada categoría; lista en
  `backend/app/data/featured.py`); el buscador filtra todo el catálogo por
  nombre o ISIN y las 4 columnas se ordenan con clic en la cabecera.
- **Comparar Carteras**: carteras con pesos y frecuencia de rebalanceo. Se
  pueden **cargar desde un .xlsx / .csv** (botón o arrastrando el archivo) o
  **pegando celdas copiadas de Excel / Google Sheets**. Formato: un bloque de 2
  columnas por cartera (hasta 5), con el nombre arriba y debajo pares
  fondo (ISIN o nombre) | peso %; el botón *Descargar plantilla* baja un ejemplo.
  Lo que no se pueda leer (fondo inexistente, peso no válido...) se deja vacío
  con un aviso, y una cartera cuyos pesos no suman 100 % se carga pero queda
  marcada.
- En los gráficos, **pulsa un nombre de la leyenda para ocultar o mostrar**
  esa serie. El eje X adapta las marcas a la escala (días, meses o años).

API (detalle en http://localhost:8000/docs): `GET /health`,
`GET /api/funds`, `GET /api/funds/featured`, `GET /api/funds/search?q=`, `POST /api/compare`,
`POST /api/portfolios/compare`, `POST /api/portfolios/import` (cuerpo: el archivo o el
texto pegado tal cual), `GET /api/portfolios/template`.

## 5. Tests

```powershell
cd backend
uv run pytest            # todos (~2 s, sin red: datos sintéticos en un directorio temporal)
uv run pytest -v         # con nombres
uv run pytest tests/test_portfolio.py
uv run pytest -k cagr -v
uv run ruff check .      # lint
cd ..\frontend
npm run build            # comprobación de tipos (tsc) + build de producción
```

| Fichero | Qué cubre |
| --- | --- |
| `tests/conftest.py` | Aísla los datos: apunta la app a un directorio temporal con datos sintéticos (nunca toca `backend/data/`) |
| `test_metrics.py` | Métricas (rentabilidad, CAGR, volatilidad, drawdown...) con series deterministas |
| `test_comparison.py` | Comparación de fondos y resolución de periodos |
| `test_portfolio.py` | Simulación de carteras y rebalanceo |
| `test_data.py` | Capa de datos: catálogo SQLite, búsqueda, esquema y lectura de la Delta |
| `test_metadata_sync.py` | SQLite en `gs://` con GCS simulado: descarga única, refresco solo si cambia, tolerancia a fallos |
| `test_portfolio_import.py` | Importación de carteras (.xlsx, .csv, pegado): formato, avisos y plantilla |
| `test_api.py` | Endpoints HTTP |

También están en VS Code (panel *Testing*), configurado en `.vscode/settings.json`.

## 6. Estructura

```
backend/
  app/
    main.py               App FastAPI (CORS, descarga del SQLite si es gs://, sirve el frontend si FPB_FRONTEND_DIST)
    api/                  Routers: funds, comparison, portfolios
    core/config.py        Settings (FPB_*)
    core/cache.py         Caché TTL en memoria
    data/delta_reader.py  Lectura de la Delta (local o gs://) + seeding sintético
    data/metadata_db.py   Consultas al SQLite de metadatos
    data/metadata_sync.py Ruta local del SQLite; copia sincronizada si es gs://
    data/catalog.py       Fachada metadatos + cotizaciones con caché
    data/synthetic.py     Generador de cotizaciones sintéticas
    services/             periods, comparison, portfolio, metrics
    schemas/              Modelos Pydantic
  tests/
  data/                   Datos locales (gitignored): muestra de 50 fondos o sintéticos
frontend/src/
  api/client.ts           Cliente HTTP tipado
  components/             Pestañas, FundCombobox, PeriodSelector, ComparisonChart
  utils/fundSearch.ts     Búsqueda de fondos en el navegador
  utils/timeAxis.ts       Marcas del eje temporal
Dockerfile                Imagen de Cloud Run: API + frontend compilado
infra/                    Terraform: infraestructura en Google Cloud (servicio, bucket, IAM, dominio, acceso de GitHub)
.github/workflows/        CI (tests en cada PR) y despliegue desde main con aprobación manual
deploy/                   Alternativa a mano: deploy.ps1 / deploy.sh (infra, dominio, GitHub y despliegue)
.claude/                  Configuración de Claude Code y slash commands (/backend, /frontend, /test)
.vscode/settings.json     Intérprete (backend/.venv) y pytest en el panel Testing
CLAUDE.md                 Contexto técnico del proyecto
DEPLOY.md                 Despliegue en Google Cloud
```

## 7. Despliegue

En Google Cloud Run, como un único servicio (API + web) que lee los datos de un
bucket de Cloud Storage. El dominio <https://fundportfoliobench.com> puede apuntar a
esta web o a la versión solo frontend (desde el 2026-12-15, a esta última):
[DEPLOY.md §8](DEPLOY.md).

- **Infraestructura**: Terraform en [infra/](infra/), ejecutado en local.
- **Código**: cada push a `main` pasa los tests y se despliega con GitHub
  Actions tras aprobarlo a mano en GitHub (environment `production`).
- **A mano, sin Terraform ni GitHub**: [deploy/deploy.ps1](deploy/deploy.ps1)
  (PowerShell) o [deploy/deploy.sh](deploy/deploy.sh) (bash) crean la misma
  infraestructura y despliegan, construyendo la imagen en tu equipo con Docker:

  ```powershell
  .\deploy\deploy.ps1 infra -Project <proyecto> -Bucket <bucket>   # una vez
  .\deploy\deploy.ps1 app   -Project <proyecto> -Bucket <bucket>   # cada despliegue
  ```
  ```bash
  bash deploy/deploy.sh infra --project <proyecto> --bucket <bucket>
  bash deploy/deploy.sh app   --project <proyecto> --bucket <bucket>
  ```

Paso a paso, costes, límite de gasto y dominio en [DEPLOY.md](DEPLOY.md). Para
probar la imagen en local:

```powershell
docker build -t fund-portfolio-bench .
docker run --rm -p 8080:8080 -v "${PWD}/backend/data:/data" `
  -e FPB_DELTA_TABLE_PATH=/data/funds_total_return -e FPB_METADATA_DB_PATH=/data/metadata_funds.db `
  fund-portfolio-bench        # http://localhost:8080
```

## 8. Estado

Fases 1–6 hechas (datos, métricas, API, web, carteras). Fase 7 en curso: web
desplegada en Cloud Run con los datos en GCS, dominio propio, infraestructura en
Terraform y despliegue con GitHub Actions. Falta el manejo de errores en la UI y
tests e2e. Detalle en
[CLAUDE.md](CLAUDE.md).

[uv]: https://docs.astral.sh/uv/
