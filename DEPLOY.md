# Despliegue en Google Cloud (Cloud Run)

La web se despliega como **un solo servicio de Cloud Run**: el contenedor
(`Dockerfile`) sirve la API (`/api`, `/health`) y el frontend compilado (`/`).
Los datos (tabla Delta + SQLite, ver *Modelo de datos* en el
[README](README.md)) están en un bucket de Cloud Storage y el servicio los lee
con una cuenta de servicio que solo puede leer ese bucket.

```
navegador (https://www.fundportfoliobench.com, §7)
   ▼
Cloud Run  fund-portfolio-bench  (escala a 0, máx. 2 instancias)
                 │  lee (cuenta de servicio fpb-web, solo lectura)
                 ▼
              gs://<bucket>/funds_total_return/   (Delta)
              gs://<bucket>/metadata_funds.db     (SQLite: se descarga al arrancar)
```

Región por defecto: `us-east1` (capa gratuita de Cloud Storage y la región de
EE. UU. más cercana a Europa). Se puede cambiar más adelante (§6).

## Coste

Con poco uso (unas pocas personas de vez en cuando) cabe en la **capa
gratuita** mensual: Cloud Run (2 M peticiones, 180.000 vCPU-s, 360.000 GiB-s),
Cloud Storage en `us-east1` (5 GB), Cloud Build (2.500 min) y Artifact
Registry (0,5 GB). Lo que se configura aquí para que no crezca:

- Cloud Run con **mínimo 0 instancias** (sin visitas no cuesta nada), **CPU solo
  durante las peticiones** y **máximo 2 instancias**.
- Sin balanceador de carga ni bases de datos gestionadas. El dominio propio usa
  el *domain mapping* de Cloud Run, gratis (§7).
- El bucket sin *soft delete* (no se paga por ficheros borrados) y Artifact
  Registry conservando solo las 2 últimas imágenes.
- Presupuesto con avisos y tope de gasto de Cloud Run (§4).

## 0. Requisitos (una vez)

1. Cuenta de Google Cloud con un **proyecto** y facturación activa (la prueba
   gratuita sirve; pásala a cuenta de pago antes de que termine o el proyecto
   se detiene).
2. **Google Cloud CLI** (PowerShell): `winget install --id Google.CloudSDK -e`.
   Abre una terminal nueva y ejecuta `gcloud init` (inicia sesión y elige el
   proyecto).

## 1. Preparación (una vez)

PowerShell, desde la raíz del repo. Las variables solo duran en esa terminal:

```powershell
$PROJECT = "<id-del-proyecto>"
$REGION  = "us-east1"
$BUCKET  = "<nombre-del-bucket>"     # único en todo GCS, p. ej. "<id-del-proyecto>-fpb-data"

gcloud config set project $PROJECT
gcloud config set run/region $REGION

# APIs necesarias
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com

# Bucket privado, en la misma región y sin soft delete
gcloud storage buckets create "gs://$BUCKET" --location $REGION `
  --uniform-bucket-level-access --public-access-prevention --soft-delete-duration 0

# Cuenta de servicio de la web: solo lectura de ese bucket
gcloud iam service-accounts create fpb-web --display-name "Fund Portfolio Bench web (lectura de datos)"
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" `
  --member "serviceAccount:fpb-web@$PROJECT.iam.gserviceaccount.com" `
  --role roles/storage.objectViewer

# Repositorio de imágenes (si no, el primer despliegue pregunta si crearlo) y
# limpieza automática: solo se guardan las 2 últimas imágenes
gcloud artifacts repositories create cloud-run-source-deploy --repository-format docker --location $REGION
gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy `
  --location $REGION --policy deploy/artifact-cleanup-policy.json --no-dry-run
```

## 2. Datos en el bucket

La web no escribe datos: los lee del bucket. Antes de desplegar, el bucket debe
contener, con el esquema de *Modelo de datos* del [README](README.md):

```
gs://<bucket>/funds_total_return/   tabla Delta (con su _delta_log/)
gs://<bucket>/metadata_funds.db     SQLite con la tabla funds
```

Cómo se generan y se suben queda fuera de este repo. Para que la web no lea
nunca una tabla a medias al actualizarla: primero los ficheros de datos nuevos,
después el `_delta_log` y, al final, el SQLite. Mejor con la Delta compactada
(pocos ficheros grandes: menos operaciones y lecturas más rápidas).

## 3. Desplegar

```powershell
.\deploy\deploy.ps1 -Project $PROJECT -Bucket $BUCKET
```

Tarda unos 3 minutos:

1. Empaqueta el repo (sin lo que ignora `.gitignore`: ~70 ficheros) y lo sube al
   bucket `run-sources-<proyecto>-<región>`, que crea Cloud Run solo (unos KB por
   despliegue).
2. Cloud Build ejecuta el `Dockerfile` (frontend con Node, backend con uv) y
   guarda la imagen en Artifact Registry (`cloud-run-source-deploy`).
3. Crea una **revisión** nueva del servicio `fund-portfolio-bench` con la cuenta de
   servicio `fpb-web`, las variables de datos y los límites, y le pasa el 100 % del
   tráfico. Lo hace público (`allUsers` puede invocarlo).
4. Imprime la URL (`https://fund-portfolio-bench-<número-de-proyecto>.<región>.run.app`;
   Cloud Run da también otra equivalente, `...-<hash>-ue.a.run.app`).

Para redesplegar tras cambiar el código, el mismo comando: crea otra revisión.

Comprobar:

```powershell
$URL = gcloud run services describe fund-portfolio-bench --format "value(status.url)"
curl.exe -s "$URL/health"
curl.exe -s -o NUL -w "%{time_total} s`n" "$URL/api/funds/featured"   # tiempo de respuesta
gcloud run services logs read fund-portfolio-bench --limit 50
```

Tiempos medidos desde España con `us-east1` y ~3.200 fondos (2026-12-06):
~0,17 s por petición sencilla (la distancia), ~0,3 s el catálogo completo (54 KB
comprimido), ~1 s la primera comparación de unos fondos (lee sus ficheros del
bucket) y ~0,2 s al repetirla (caché). La primera petición tras un rato sin
visitas tarda unos segundos más (arranque en frío: levantar el contenedor y
descargar el SQLite).

## 4. Límite de gasto

Un presupuesto de Google Cloud por sí solo **solo avisa**; no para nada.

1. **Presupuesto con avisos**: consola → *Facturación* → *Presupuestos y
   alertas* → *Crear presupuesto*. Ámbito: el proyecto; importe: el límite
   mensual (p. ej. 50 €); avisos al 50 %, 90 % y 100 % del gasto real, por email.
2. **Tope de gasto de Cloud Run**: un presupuesto con *spend cap* que, al
   superarse, **pausa todos los servicios de Cloud Run del proyecto** (la web
   responde con error 5xx) hasta el día 1 del mes siguiente o hasta que lo
   levantes a mano. Se configura en la consola de facturación o con la Budget
   API; ver [Billing settings for services](https://docs.cloud.google.com/run/docs/configuring/billing-settings)
   y sus enlaces. Cloud Run es lo único de este despliegue cuyo coste puede
   crecer con el tráfico.
3. Ya incluido en `deploy.ps1`: `--max-instances 2` y `--min-instances 0`.
4. Opcional, último recurso: desvincular la facturación del proyecto
   automáticamente al superar el presupuesto
   ([Disable billing usage with notifications](https://docs.cloud.google.com/billing/docs/how-to/disable-billing-with-notifications)).
   Para todo el proyecto, los avisos llegan con horas de retraso y los
   recursos pueden borrarse (datos y código se pueden volver a subir).

## 5. Actualizar

| Qué | Cómo | Cuándo se ve |
| --- | --- | --- |
| Datos | Subir la versión nueva al bucket (§2) | Catálogo en ≤ 5 min (`FPB_METADATA_REFRESH_SECONDS`); cotizaciones en ≤ 15 min (`FPB_CACHE_TTL_SECONDS`) o al redesplegar |
| Código | `git pull` y `.\deploy\deploy.ps1 -Project $PROJECT -Bucket $BUCKET` | Al terminar el despliegue |

## 6. Cambiar de región (p. ej. a Europa)

La región de un bucket no se puede cambiar: crea otro en la región nueva (§1),
dale lectura a `fpb-web`, sube los datos (§2), despliega con
`-Region <region> -Bucket <bucket-nuevo>` y borra el servicio y el bucket
antiguos (`gcloud run services delete fund-portfolio-bench --region us-east1`,
`gcloud storage rm --recursive gs://<bucket-antiguo>`). Fuera de EE. UU. el
almacenamiento ya no entra en la capa gratuita (con ~170 MB son céntimos al mes).

El dominio propio va ligado a la región: hay que recrear los mapeos en la
nueva (§7).

## 7. Dominio propio: `www.fundportfoliobench.com`

```
www.fundportfoliobench.com   DNS en Cloudflare: CNAME www → ghs.googlehosted.com
fundportfoliobench.com       DNS en Cloudflare: 4 A + 4 AAAA de Google
   │  (todos DNS only, sin proxy)
   ▼
Cloud Run domain mapping (certificado HTTPS de Google) ──► servicio fund-portfolio-bench
```

- **Dominio y DNS**: Cloudflare Registrar (~10,5 $/año, renovación automática).
- **`www` y la raíz**: un *domain mapping* de Cloud Run para cada uno, gratis.
  Se crean con `.\deploy\domain.ps1 -Project <proyecto>` (`www`, por defecto) y
  `-Domain fundportfoliobench.com` (raíz); el script muestra los registros DNS
  que pide Google y el estado del certificado. Las dos direcciones sirven la
  web. Requisitos: el dominio verificado en Google Search Console **con la misma
  cuenta que usa `gcloud`** (registro TXT en Cloudflare) y
  `gcloud components install beta`.
- Los registros deben ir **sin proxy** (nube gris): con proxy, Google no emite
  el certificado, y en España las IPs de Cloudflare se bloquean durante los
  partidos de LaLiga (por eso la raíz no se redirige con Cloudflare).
- El código no depende del dominio (la API se llama con rutas relativas `/api`)
  y redesplegar no lo afecta: el mapeo apunta al servicio.
- El *domain mapping* está en *preview* y solo existe en algunas regiones
  ([lista](https://cloud.google.com/run/docs/mapping-custom-domains)). Si da
  problemas, la alternativa es Firebase Hosting con rewrite a Cloud Run.

Comprobar:

```powershell
curl.exe -s https://www.fundportfoliobench.com/health   # {"status":"ok"}
curl.exe -s https://fundportfoliobench.com/health       # {"status":"ok"}
```

## 8. Problemas

| Síntoma | Qué hacer |
| --- | --- |
| El despliegue falla por permisos en Cloud Build | Da a la cuenta de servicio de Compute el rol de builder: `$N = gcloud projects describe $PROJECT --format "value(projectNumber)"` y `gcloud projects add-iam-policy-binding $PROJECT --member "serviceAccount:$N-compute@developer.gserviceaccount.com" --role roles/run.builder` |
| La web carga pero sin fondos / error 500, y en los logs `403` o `Permission denied` de GCS | Falta el rol `roles/storage.objectViewer` de `fpb-web` en el bucket (§1) |
| `No se pudo descargar el SQLite de metadatos al arrancar` en los logs | Revisa `FPB_METADATA_DB_PATH` (`gcloud run services describe fund-portfolio-bench`) y que el fichero esté en el bucket |
| La web devuelve 5xx de golpe y la consola muestra un aviso de tope de gasto | Se ha alcanzado el tope de Cloud Run (§4): espera al mes siguiente o súbelo/quítalo en la consola |
| La primera visita tarda varios segundos | Arranque en frío. `--min-instances 1` lo evita, pero deja una instancia siempre encendida (deja de ser gratis) |
| `domain.ps1`: "Dominio no verificado" | La cuenta de `gcloud` (`gcloud auth list`) no ha verificado el dominio en Search Console (§7) |
| Error de certificado más de 24 h | Algún registro del dominio está con proxy: ponerlo en *DNS only* |
