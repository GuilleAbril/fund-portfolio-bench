# Fund Portfolio Bench

Aplicación web para comparar fondos de inversión y carteras de fondos.

## Stack

- **Backend**: Python 3.12, FastAPI, Polars, deltalake (delta-rs). Gestor: `uv`.
- **Frontend**: Vite + React + TypeScript, React Query, Recharts.
- **Datos**: tabla Delta particionada por ISIN + SQLite de metadatos. Local: `backend/data/` (gitignored). Producción: GCS (`gs://`).
- **Repo**: monorepo (`backend/` + `frontend/` + `.claude/`), **público** en GitHub.
  Nada de datos, secretos ni rutas personales. La documentación de este repo no
  menciona cómo ni con qué se generan los datos: solo el contrato que espera el
  backend (ver *Modelo de datos*).
- **Ramas** (decisión del usuario, 2026-12-08): se trabaja en `develop` (push ahí solo
  pasa CI). `main` = producción: cada push a `main` lanza el despliegue (con aprobación
  manual). Nunca commitear/pushear a `main` ni mergear sin que el usuario lo pida; para
  desplegar, merge `develop` -> `main` (local + push, o PR en GitHub).

## Estructura

```
backend/app/
  main.py               App FastAPI, CORS, lifespan (descarga el SQLite si es gs://)
  api/                  Routers: funds, comparison, portfolios
  core/config.py        Settings (pydantic-settings, prefijo de entorno FPB_)
  core/cache.py         Caché TTL en memoria
  data/metadata_db.py   Lectura del SQLite de metadatos (siembra sintética); conexiones que se cierran siempre
  data/metadata_sync.py Ruta local del SQLite; si FPB_METADATA_DB_PATH es gs://, copia local sincronizada
  data/synthetic.py     Generador de cotizaciones sintéticas (MBG por ISIN)
  data/delta_reader.py  Lectura de la tabla Delta (local o GCS) + seeding local. La `DeltaTable` queda
                        abierta entre peticiones (refresco cada 5 min; con gs:// se abre al arrancar)
  data/featured.py      Fondos destacados por categoría (vista por defecto de Fondos disponibles)
  data/catalog.py       Fachada: metadatos (SQLite) + cotizaciones (Delta) con caché
  services/periods.py   Resolución de periodos y rentabilidad (CAGR / periodo)
  services/comparison.py  Comparación de fondos
  services/portfolio.py   Simulación y comparación de carteras (rebalanceo)
  services/metrics.py   Cálculo de métricas con Polars
  services/portfolio_import.py  Importar carteras (.xlsx/.csv/pegado, formato de bloques) + plantilla
  schemas/              Modelos Pydantic
backend/tests/          Tests con datos sintéticos deterministas
frontend/src/
  api/client.ts         Cliente HTTP tipado
  components/           FundCombobox, PeriodSelector, ComparisonChart, PortfolioImport, pestañas
  utils/fundSearch.ts   Búsqueda de fondos en cliente (selectores y Fondos disponibles) sobre `fundsQuery`
  utils/timeAxis.ts     Ticks de calendario del eje X (d3-scale `scaleUtc`) y etiquetas en español
  App.tsx               Shell con 3 pestañas
Dockerfile              Imagen única de Cloud Run: node (npm run build) + python/uv; FastAPI sirve
                        /api y el frontend en / (FPB_FRONTEND_DIST=/app/static, FPB_SEED_SYNTHETIC=false)
infra/                  Terraform (provider google ~> 8, estado en gs://<proyecto>-tfstate, se aplica en
                        local, nunca desde GitHub): APIs, bucket de datos (prevent_destroy), fpb-web,
                        Artifact Registry, servicio Cloud Run (ignora la imagen, build_config, scaling
                        de servicio), allUsers invoker, domain mappings (ignora campos que los recrearían)
                        y github.tf (Workload Identity: solo repo + refs/heads/main + environment
                        production; cuenta fpb-deployer: run.developer, actAs fpb-web, AR writer).
                        imports.tf adopta lo creado a mano (plan verificado: 0 change, 0 destroy).
                        terraform.tfvars gitignored
.github/workflows/      ci.yml (PR y ramas: ruff, pytest, npm build; workflow_call) y deploy.yml (push a
                        main/manual: ci -> aprobación del environment production -> docker build en el
                        runner -> push a AR con tag = SHA -> `gcloud run services update --image`)
deploy/deploy.ps1|.sh   Alternativa a Terraform/Actions, mismos pasos y valores: infra | github | domain |
                        app (-Build local = docker en el equipo + push, o cloud = --source). Si cambian
                        CPU/memoria/instancias/env, cambiar en infra/ y en los dos scripts
DEPLOY.md               Guía para personas: §1 Terraform, §3.1 Actions, §3.2 a mano, §4 infra a mano,
                        §5 límite de gasto, §8 dominio propio
                        Subir los datos al bucket NO es de este repo (decisión del usuario): aquí
                        solo crear recursos y desplegar; la web solo exige el contrato de datos
```

## Comandos

| Acción            | Comando                                                       |
| ----------------- | ------------------------------------------------------------- |
| Instalar backend  | `cd backend && uv sync`                                       |
| Arrancar API      | `cd backend && uv run uvicorn app.main:app --reload`          |
| Tests backend     | `cd backend && uv run pytest`                                 |
| Lint backend      | `cd backend && uv run ruff check .`                           |
| Instalar frontend | `cd frontend && npm install`                                  |
| Arrancar frontend | `cd frontend && npm run dev`                                  |
| Build / tipos     | `cd frontend && npm run build`                                |

Guía completa de uso, variables y tests para personas: `README.md`. VS Code:
`.vscode/settings.json` fija el intérprete en `backend/.venv` y pytest en el
panel Testing.

## Modelo de datos

**Metadatos** — SQLite `metadata_funds.db`, tabla `funds`:

| Columna      | Tipo | Descripción                                     |
| ------------ | ---- | ----------------------------------------------- |
| `isin`       | str  | Identificador del fondo (clave)                 |
| `name`       | str  | Nombre del fondo                                |
| `start_date` | str  | Primera fecha con datos en la Delta (`YYYY-MM-DD`) |
| `end_date`   | str  | Última fecha con datos en la Delta (`YYYY-MM-DD`)  |

Es la **única** tabla del SQLite que usa la web, y la lee en modo `ro`
(`metadata_db._connect`). La pestaña *Fondos disponibles* muestra sus 4
columnas: por defecto 25 destacados (`GET /api/funds/featured`, round-robin
entre las categorías de `featured.py`, saltando ISINs no cargados); al escribir
en el buscador filtra en cliente todo el catálogo (`GET /api/funds`) por
nombre/ISIN (`fundSearch.ts`: primero la frase seguida; si nadie la tiene, palabras
sueltas) y ordena por columna. El backend y
el frontend nunca escriben datos (excepción: la siembra sintética local). El
SQLite puede traer otras tablas: el backend las ignora.

**Cotizaciones** — tabla Delta particionada por `isin`, columnas `isin` (str),
`date` (date), `total_return` (float64). `total_return` es un índice de
rentabilidad total (nivel, dividendos reinvertidos), no un retorno diario; una
fila por `(isin, date)`, solo días hábiles. La misma ruta de código sirve para
local (carpeta `data/`) y para GCP (URI `gs://`), configurable con
`FPB_DELTA_TABLE_PATH`.

Esta Delta + la tabla `funds` son el **contrato de datos** del backend: quien
genere los datos debe escribir exactamente este esquema (`funds.start_date` /
`end_date` = primera / última fecha del fondo en la Delta). Si cambia, cambian
`metadata_db.py` (`_SELECT`, siembra), `schemas/funds.py`, `frontend/src/types.ts`
y los tests. El catálogo real tiene miles de fondos.

**Carpetas de datos** (ninguna va a git):

| Carpeta | Qué hay |
| ------- | ------- |
| `backend/data/` | **Muestra de 50 fondos reales** (2026-12-06): los de `featured.py` por prioridad. La usa el backend por defecto. En un clon nuevo no existe y se siembran datos sintéticos |
| `../fund-portfolio-bench-data/` | **Carga completa** (2026-12-06: 3231 fondos, 8,35 M filas, Delta ~133 MB compactada, SQLite ~1,6 MB), fuera del repo. Se sube **a mano** a GCS, de donde lee la web desplegada |

Para usar la carga completa en local (rutas relativas a `backend/`):
`FPB_DELTA_TABLE_PATH=../../fund-portfolio-bench-data/funds_total_return`,
`FPB_METADATA_DB_PATH=../../fund-portfolio-bench-data/metadata_funds.db`,
`FPB_SEED_SYNTHETIC=false`.

**SQLite en GCS** — SQLite no abre ficheros remotos. Con
`FPB_METADATA_DB_PATH=gs://...`, `metadata_sync.resolve_db_path()` descarga el
`.db` a `FPB_METADATA_LOCAL_CACHE` (vacío => temp del sistema) en el arranque
(`lifespan`) y, como mucho cada `FPB_METADATA_REFRESH_SECONDS` (300), consulta
solo la `generation` del blob y lo re-descarga si cambió (descarga a
`.download` + `os.replace` atómico). Si GCS falla y hay copia, se sigue
sirviendo. El backend solo lee. Decisión tomada frente a Cloud SQL (~8-10 €/mes
siempre encendida), Firestore (sin `LIKE`, obliga a remodelar), BD externas
(latencia por consulta) y Cloud Storage FUSE (lento e inestable con SQLite): coste
≈ 0 y consultas locales en microsegundos. Límite: la app no puede escribir; si
algún día guarda datos de usuarios, pasar a una BD gestionada.
Tests: `tests/test_metadata_sync.py` (GCS simulado, `_blob` parcheado).

**Seeding sintético** — con `FPB_SEED_SYNTHETIC=true` (por defecto), si faltan
la tabla Delta o el SQLite en local se generan datos sintéticos deterministas.
Permite ejecutar y testear sin GCP. No afecta a rutas `gs://`.

**Periodos y rentabilidad**: si el periodo abarca ≥ 1 año se muestra el CAGR;
si es menor (p. ej. YTD) se muestra la rentabilidad simple del periodo. La
leyenda del gráfico rotula siempre `CAGR / Rentabilidad periodo`.

## Convenciones

- **Polars**: usar `LazyFrame` / `scan_delta` para que el filtro por `isin`
  haga poda de particiones. Materializar con `.collect()` lo más tarde posible.
- **Retornos**: retorno simple (aritmético) entre observaciones consecutivas.
- **Anualización**: `trading_days_per_year` (252 por defecto, configurable).
- **Configuración**: vía `Settings` en `core/config.py`. Variables de entorno
  con prefijo `FPB_`. Las credenciales de GCP van en `.env` (gitignored),
  nunca en el código ni en `.claude/`.
- **Fuente de datos**: tabla Delta en `FPB_DELTA_TABLE_PATH` (local o `gs://`).
  En local se siembra sintéticamente si falta (`FPB_SEED_SYNTHETIC`).
- **Importar carteras** (`POST /api/portfolios/import`, cuerpo crudo sin multipart; se
  detecta .xlsx por los bytes `PK`, si no CSV/TSV): formato de bloques, 2 columnas por
  cartera (nombre arriba; fondo ISIN/nombre | peso %; cabecera "Peso" opcional), máx. 5,
  1 MB. Siempre devuelve 5 carteras + `issues`; lo ilegible va a `null` (fondo o peso)
  y se rellena el resto. Nombres: exacto sin tildes/mayúsculas; ambiguo => pedir ISIN.
  openpyxl + defusedxml (archivos no confiables). Plantilla: `GET /api/portfolios/template`
  con fondos de ejemplo del catálogo.
- **Gráfico** (`ComparisonChart`): eje X temporal con ticks calculados por
  `timeTicks()` (días/semanas/meses/años según el rango; 1 ene -> año, día 1 ->
  mes, resto -> "15 mar"). La leyenda son botones: clic oculta/muestra la serie
  (`hide` de Recharts), recordada por `ChartSeries.id` (ISIN o nombre de cartera).

## Estado y fases

- [x] Fase 1 — Andamiaje del monorepo y `.claude/`
- [x] Fase 2 — Capa de datos (Delta/GCS + modo sintético)
- [x] Fase 3 — Servicio de métricas con tests
- [x] Fase 4 — Metadatos SQLite + API (comparación de fondos y carteras)
- [x] Fase 5 — Frontend: pestañas Comparar Fondos y Fondos Disponibles
- [x] Fase 6 — Carteras: simulación con pesos y rebalanceo
- [ ] Fase 7 — Pulido: despliegue en Cloud Run con datos GCS, manejo de errores, e2e
  - [x] Repo público en GitHub (2026-12-06, `GuilleAbril/fund-portfolio-bench`). Falta decidir
        licencia. `bypassPermissions` está en `.claude/settings.local.json` (gitignored)
  - [x] SQLite en GCS: descarga al arrancar + refresco por `generation` (`metadata_sync.py`)
  - [x] Dockerfile + scripts (`deploy/`) + `DEPLOY.md` (2026-12-06). Decisiones del usuario:
        web **pública** (sin login), región **us-east1** (si tarda, mover a Europa: DEPLOY.md §6),
        límite ~50 €/mes (presupuesto con avisos + tope de gasto de Cloud Run + máx. 2 instancias).
        Un solo servicio: FastAPI sirve también `frontend/dist` (`main.mount_frontend`)
  - [x] Primer despliegue (2026-12-06): https://fund-portfolio-bench-322287796757.us-east1.run.app
        (revisión 00001, build ~3 min). Lee Delta + SQLite de `gs://fund-portfolio-bench-data` sin
        errores. Desde España: ~0,17 s base, 1ª comparación ~1-3,7 s (lee del bucket), repetida ~0,2 s
  - [x] Dominio propio en Cloud Run (2026-12-06; desde el 2026-12-15 apunta a la versión solo frontend):
        https://fundportfoliobench.com y https://www.fundportfoliobench.com. Dominio y DNS en
        Cloudflare (todo *DNS only*: LaLiga bloquea sus IPs en España); `www` y raíz → un domain
        mapping de Cloud Run cada uno (`deploy.ps1 domain` o Terraform `domains`, DEPLOY.md §8).
        Tutorial: `notas/dominio-propio.md` (gitignored)
  - [x] Importar carteras desde .xlsx/.csv o celdas pegadas + plantilla (2026-12-06)
  - [x] Terraform (`infra/`) + GitHub Actions con aprobación manual + `deploy.sh` (2026-12-08).
        Estado en `gs://fund-portfolio-bench-tfstate` (versionado); `apply`: 14 importados, 8
        nuevos, 0 cambios. Environment `production` (reviewer + solo main + 6 variables). Primer
        despliegue desde Actions OK (revisión 00003, tag = SHA); después `plan` = No changes.
        Imágenes con `--provenance=false` (si no, índice + attestation = 3 versiones por
        despliegue y la limpieza "conservar 2" no cuadra). Tutorial: `notas/terraform-y-github-actions.md`
  - [x] `DeltaTable` reutilizada y selectores de fondo con búsqueda en cliente (2026-12-12).
        Desde España contra GCS, 2 carteras con fondos nuevos: de 15-19 s a 2,2-2,6 s
  - [x] Dominio a la versión solo frontend (decisión del usuario, 2026-12-14; DNS cambiado el
        2026-12-15): `fundportfoliobench.com` y `www` los sirve Firebase. Cloud Run y sus domain
        mappings **siguen encendidos** para poder volver (DEPLOY.md §8, *A qué web apunta*); esta web
        sigue en la URL run.app. No apagar sin pedirlo
  - [ ] Manejo de errores en la UI y tests e2e

## Pendiente del usuario

1. GCP (2026-12-06): proyecto `fund-portfolio-bench` (sin organización), APIs activas,
   bucket `gs://fund-portfolio-bench-data` (us-east1, privado, sin soft delete) y cuenta
   de servicio `fpb-web` (objectViewer en el bucket) creados. Presupuestos: límite de
   gasto de Cloud Run 50 €/mes (pausa el servicio) + aviso de 10 €/mes en toda la cuenta
   de facturación. Artifact Registry `cloud-run-source-deploy` (us-east1, guarda 2 imágenes).
   Datos subidos y web desplegada el 2026-12-06. Falta decidir licencia del repo.
2. ~~Confirmar la semántica de `total_return`~~: confirmado, es un índice de
   rentabilidad total (nivel).
