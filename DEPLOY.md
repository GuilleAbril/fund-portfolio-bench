# Despliegue en Google Cloud (Cloud Run)

La web se despliega como **un solo servicio de Cloud Run**: el contenedor
(`Dockerfile`) sirve la API (`/api`, `/health`) y el frontend compilado (`/`).
Los datos (tabla Delta + SQLite, ver *Modelo de datos* en el
[README](README.md)) están en un bucket de Cloud Storage y el servicio los lee
con una cuenta de servicio que solo puede leer ese bucket.

```
navegador (URL run.app, o el dominio propio si apunta aquí: §8)
   ▼
Cloud Run  fund-portfolio-bench  (escala a 0, máx. 2 instancias)
                 │  lee (cuenta de servicio fpb-web, solo lectura)
                 ▼
              gs://<bucket>/funds_total_return/   (Delta)
              gs://<bucket>/metadata_funds.db     (SQLite: se descarga al arrancar)
```

Cada pieza tiene un responsable:

| Qué | Habitual | Alternativa a mano |
| --- | --- | --- |
| **Infraestructura** (APIs, bucket, cuentas e IAM, Artifact Registry, servicio, dominio, acceso de GitHub) | Terraform en `infra/`, desde local (§1) | `deploy/deploy.ps1` o `deploy/deploy.sh`, pasos `infra`, `domain` y `github` (§4) |
| **Código** (imagen y revisión nueva) | GitHub Actions: push a `main` y tu aprobación (§3.1) | `deploy.ps1` / `deploy.sh app`, con la imagen construida en tu equipo o en Cloud Build (§3.2) |
| **Datos** | Se suben a mano al bucket. Cómo se generan queda fuera de este repo (§2) | — |

Región por defecto: `us-east1` (capa gratuita de Cloud Storage y la región de
EE. UU. más cercana a Europa). Se puede cambiar más adelante (§7).

## Coste

Con poco uso (unas pocas personas de vez en cuando) cabe en la **capa
gratuita** mensual: Cloud Run (2 M peticiones, 180.000 vCPU-s, 360.000 GiB-s),
Cloud Storage en `us-east1` (5 GB), Cloud Build (2.500 min) y Artifact
Registry (0,5 GB). GitHub Actions es gratis en repos públicos, y Workload
Identity y el estado de Terraform (unos KB) cuestan ≈ 0. Lo que evita que el
gasto crezca:

- Cloud Run con **mínimo 0 instancias** (sin visitas no cuesta nada), **CPU solo
  durante las peticiones** y **máximo 2 instancias**.
- Sin balanceador de carga ni bases de datos gestionadas. El dominio propio usa
  el *domain mapping* de Cloud Run, que es gratis (§8).
- El bucket sin *soft delete* (no se paga por ficheros borrados) y Artifact
  Registry conservando solo las 2 últimas imágenes.
- Presupuesto con avisos y tope de gasto de Cloud Run (§5).

## 0. Requisitos (una vez)

1. Cuenta de Google Cloud con un **proyecto** y facturación activa.
2. **Google Cloud CLI**: `winget install --id Google.CloudSDK -e` (Windows) o
   [la guía de instalación](https://cloud.google.com/sdk/docs/install). Abre una
   terminal nueva y ejecuta `gcloud init` (inicia sesión y elige el proyecto).
3. **Terraform** ≥ 1.7: `winget install --id Hashicorp.Terraform -e`. No hace
   falta si usas la alternativa a mano (§4).
4. **Docker**, solo para construir la imagen en tu equipo (§3.2).

## 1. Infraestructura con Terraform

`infra/` describe todo lo que la web necesita en Google Cloud:

| Fichero | Qué crea |
| --- | --- |
| `main.tf` | APIs, bucket de datos (privado, sin soft delete, `prevent_destroy`), cuenta `fpb-web` con lectura del bucket, Artifact Registry con limpieza, servicio de Cloud Run (CPU, memoria, instancias, variables `FPB_*`), acceso público (`allUsers` → `run.invoker`) y domain mappings |
| `github.tf` | Acceso de GitHub Actions sin claves (Workload Identity Federation) y la cuenta `fpb-deployer` |
| `imports.tf` | Adopta los recursos que se crearon a mano antes de Terraform |

Terraform manda en la **configuración** del servicio. La **imagen** la cambia cada
despliegue (§3) y Terraform la ignora. Se quedan fuera, a mano:

- El contenido del bucket (§2).
- Los presupuestos y el tope de gasto (§5), que viven en la cuenta de facturación.
- La verificación del dominio y el DNS en Cloudflare (§8).

Terraform se ejecuta **en local, no en GitHub**: dar permisos para cambiar IAM a
un repo público no compensa para algo que cambia tan poco.

### Primera vez

PowerShell, desde `infra/`:

```powershell
$PROJECT = "<id-del-proyecto>"
# Credenciales para Terraform (una vez por equipo). En el navegador: la misma cuenta
# que gcloud y marcar las casillas de permisos (Google las muestra desmarcadas)
gcloud auth application-default login

# Bucket del estado de Terraform, con versionado (una vez; es lo único fuera de Terraform)
gcloud storage buckets create "gs://$PROJECT-tfstate" --project $PROJECT --location us-east1 `
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update "gs://$PROJECT-tfstate" --versioning

copy terraform.tfvars.example terraform.tfvars   # rellénalo; está en .gitignore
terraform init -backend-config="bucket=$PROJECT-tfstate"
terraform plan
terraform apply
```

- **Proyecto con los recursos ya creados a mano** (como el actual): `imports.tf`
  los adopta. El plan debe decir `N to import` y **`0 to change, 0 to destroy`**.
  Si sale otra cosa, no apliques y revisa qué difiere (§9). Con este proyecto,
  lo único nuevo es el acceso de GitHub: la API `sts`, el pool y el provider de
  Workload Identity, `fpb-deployer` y sus 4 permisos.
- **Proyecto nuevo**: borra `imports.tf` antes del plan. El servicio se crea con
  una imagen de ejemplo de Google hasta el primer despliegue (§3). Después,
  sube los datos (§2).

Al terminar, `terraform output` muestra la URL, las variables para GitHub
(§3.1) y los registros DNS de cada dominio (§8).

### Cambios

Edita los `.tf` (o `terraform.tfvars`), `terraform plan` y `terraform apply`. Por
ejemplo, `max_instances` o un dominio más en `domains`. Si cambias un valor que
también está en `deploy/deploy.ps1` y `deploy/deploy.sh` (CPU, memoria,
instancias...), cámbialo también allí, para que un despliegue a mano no lo
revierta.

## 2. Datos en el bucket

La web no escribe datos: los lee del bucket. Antes del primer despliegue, el
bucket debe contener, con el esquema de *Modelo de datos* del
[README](README.md):

```
gs://<bucket>/funds_total_return/   tabla Delta (con su _delta_log/)
gs://<bucket>/metadata_funds.db     SQLite con la tabla funds
```

Cómo se generan y se suben queda fuera de este repo. Para que la web no lea
nunca una tabla a medias al actualizarla, el orden es: primero los ficheros de
datos nuevos, después el `_delta_log` y al final el SQLite. Mejor con la Delta
compactada (pocos ficheros grandes: menos operaciones y lecturas más rápidas).

## 3. Desplegar el código

### 3.1 GitHub Actions (habitual)

| Workflow | Cuándo | Qué hace |
| --- | --- | --- |
| `ci.yml` | Cada PR y cada push fuera de `main` | `ruff`, `pytest` (datos sintéticos) y `npm run build`. Sin acceso a Google Cloud |
| `deploy.yml` | Push a `main` o botón *Run workflow* | Los mismos tests → **espera tu aprobación** → construye la imagen en el runner de GitHub → la sube a Artifact Registry (etiqueta = commit) → cambia la imagen del servicio → comprueba `/health` |

`deploy.yml` solo cambia la imagen; el resto de la configuración es de Terraform.
GitHub entra en Google Cloud con Workload Identity, sin claves guardadas. Google
solo acepta la entrada si viene de este repo, de la rama `main` y del environment
`production`. Una PR o un fork no pueden desplegar.

**Configuración (una vez)**, en GitHub → *Settings* → *Environments* → *New
environment* `production`:

1. *Required reviewers*: tú. Así cada despliegue espera tu aprobación.
2. *Deployment branches and tags* → *Selected branches* → `main`.
3. *Environment variables*: las 6 de `terraform output github_variables` (o las
   que imprime `deploy.ps1 github`, §4): `GCP_PROJECT_ID`, `GCP_REGION`,
   `GCP_WORKLOAD_IDENTITY_PROVIDER`, `GCP_DEPLOYER_SA`, `CLOUD_RUN_SERVICE` y
   `ARTIFACT_REPOSITORY`. Ninguna es secreta.

**Ramas**: se trabaja en `develop`. Ahí cada push solo pasa los tests. `main`
es lo que está en producción, y cada push a `main` lanza *Deploy*.

**Desplegar**: lleva `develop` a `main`. Puede ser con una PR en GitHub
(`develop` → `main`, *Merge*) o en local:

```powershell
git checkout main; git pull
git merge develop
git push
git checkout develop
```

Después, en *Actions* → *Deploy* → *Review deployments* → *Approve and deploy*.
Tarda unos 3–4 minutos. Si no apruebas, no se despliega: la ejecución se queda
esperando y se puede cancelar.

**Volver atrás**: `git revert` del commit en `main` y push (luego, `develop`
se pone al día con un merge de `main`). También puedes abrir la ejecución de
*Deploy* de un commit anterior → *Re-run all jobs*.

### 3.2 A mano desde tu equipo

```powershell
.\deploy\deploy.ps1 app -Project $PROJECT -Bucket $BUCKET               # imagen construida en tu equipo
.\deploy\deploy.ps1 app -Project $PROJECT -Bucket $BUCKET -Build cloud  # construida en Cloud Build
```
```bash
bash deploy/deploy.sh app --project "$PROJECT" --bucket "$BUCKET"
bash deploy/deploy.sh app --project "$PROJECT" --bucket "$BUCKET" --build cloud
```

- **`local` (por defecto)**: construye con Docker en tu equipo y sube la imagen a
  Artifact Registry. No gasta Cloud Build ni minutos de GitHub. La etiqueta es el
  commit, con `-dirty-<hora>` si hay cambios sin commitear.
- **`cloud`**: `gcloud run deploy --source`. Sube el código (lo que no ignora
  `.gitignore`) y lo construye Cloud Build (~3 min, dentro de su capa gratuita).

En los dos casos crea la revisión con la configuración completa (la misma que
Terraform) y hace el servicio público. Equivale a estos comandos:

```powershell
$IMAGE = "us-east1-docker.pkg.dev/$PROJECT/cloud-run-source-deploy/fund-portfolio-bench:<etiqueta>"
gcloud auth configure-docker us-east1-docker.pkg.dev       # una vez por equipo
docker build --platform linux/amd64 --provenance=false -t $IMAGE .   # amd64 para Cloud Run; sin attestation (§9)
docker push $IMAGE
gcloud run services update fund-portfolio-bench --region us-east1 --image $IMAGE
```

Comprobar:

```powershell
$URL = gcloud run services describe fund-portfolio-bench --region us-east1 --format "value(status.url)"
curl.exe -s "$URL/health"
curl.exe -s -o NUL -w "%{time_total} s`n" "$URL/api/funds/featured"   # tiempo de respuesta
gcloud run services logs read fund-portfolio-bench --region us-east1 --limit 50
```

Tiempos medidos desde España con `us-east1` y ~3.200 fondos (2026-12-06):

- ~0,17 s por petición sencilla (la distancia).
- ~0,3 s el catálogo completo (54 KB comprimido).
- ~1 s la primera comparación de unos fondos (lee sus ficheros del bucket) y
  ~0,2 s al repetirla (caché).
- La primera petición tras un rato sin visitas tarda unos segundos más
  (arranque en frío: levantar el contenedor y descargar el SQLite).

## 4. Infraestructura a mano, sin Terraform

`deploy/deploy.ps1` (PowerShell) y `deploy/deploy.sh` (bash) tienen los mismos
pasos que Terraform en forma de comandos `gcloud`. Todos son idempotentes:
crean lo que falta y no tocan lo que ya existe. Por orden:

```powershell
.\deploy\deploy.ps1 infra  -Project $PROJECT -Bucket $BUCKET   # APIs, bucket, fpb-web, Artifact Registry
#   ...subir los datos (§2)...
.\deploy\deploy.ps1 app    -Project $PROJECT -Bucket $BUCKET   # primer despliegue (§3.2)
.\deploy\deploy.ps1 domain -Project $PROJECT -Domain www.example.com   # opcional (§8)
.\deploy\deploy.ps1 github -Project $PROJECT                   # opcional: acceso de GitHub Actions (§3.1)
```
```bash
bash deploy/deploy.sh infra  --project "$PROJECT" --bucket "$BUCKET"
bash deploy/deploy.sh app    --project "$PROJECT" --bucket "$BUCKET"
bash deploy/deploy.sh domain --project "$PROJECT" --domain www.example.com
bash deploy/deploy.sh github --project "$PROJECT"
```

Opciones comunes: `-Region` / `--region` (`us-east1`), `-Service` /
`--service`, `-MaxInstances` / `--max-instances` (2). `github` saca el repo del
remoto `origin` (o `-GitHubRepo` / `--github-repo propietario/nombre`).

Las dos vías pueden convivir: los scripts usan los mismos nombres y valores que
`infra/`. Si después pasas a Terraform, `imports.tf` adopta lo creado con los
scripts.

## 5. Límite de gasto

Fuera de Terraform: vive en la cuenta de facturación, no en el proyecto. Un
presupuesto de Google Cloud por sí solo **solo avisa**; no para nada.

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
3. Ya configurado en Terraform y en los scripts: mínimo 0 y máximo 2 instancias.
4. Opcional, último recurso: desvincular la facturación del proyecto
   automáticamente al superar el presupuesto
   ([Disable billing usage with notifications](https://docs.cloud.google.com/billing/docs/how-to/disable-billing-with-notifications)).
   Afecta a todo el proyecto y los avisos llegan con horas de retraso. Los
   recursos pueden borrarse, pero datos y código se pueden volver a subir.

## 6. Actualizar

| Qué | Cómo | Cuándo se ve |
| --- | --- | --- |
| Datos | Subir la versión nueva al bucket (§2) | Catálogo en ≤ 5 min (`FPB_METADATA_REFRESH_SECONDS`); cotizaciones en ≤ 15 min (`FPB_CACHE_TTL_SECONDS`) o al redesplegar |
| Código | Merge de `develop` a `main` + aprobar (§3.1), o `deploy.ps1` / `deploy.sh app` (§3.2) | Al terminar el despliegue |
| Infraestructura | `terraform plan` / `apply` (§1) | Al aplicar (si cambia el servicio, crea una revisión nueva) |

## 7. Cambiar de región (p. ej. a Europa)

La región de un bucket no se puede cambiar, así que hacen falta un bucket nuevo y
recrear el servicio, el repositorio de imágenes y los domain mappings.

**Con Terraform:**

1. Pon `deletion_protection = false` en el servicio y aplica.
2. Saca el bucket viejo del estado: `terraform state rm google_storage_bucket.data
   google_storage_bucket_iam_member.web_reads_data`. Tiene `prevent_destroy` y así
   no se borra.
3. Cambia `region` y `data_bucket` en `terraform.tfvars` y aplica.
4. Sube los datos al bucket nuevo (§2) y despliega (§3).
5. Cambia `GCP_REGION` en GitHub.
6. Cuando todo funcione, borra el bucket viejo:
   `gcloud storage rm --recursive gs://<bucket-antiguo>`.

**Con los scripts**: `infra`, datos, `app` y `domain` con `-Region <region>
-Bucket <bucket-nuevo>`. Después borra el servicio y el bucket antiguos
(`gcloud run services delete fund-portfolio-bench --region us-east1`).

Fuera de EE. UU. el almacenamiento ya no entra en la capa gratuita (con ~170 MB
son céntimos al mes). Hay que revisar los registros DNS (§8).

## 8. Dominio propio: `fundportfoliobench.com`

### A qué web apunta

El dominio puede apuntar a esta web o a la versión
[solo frontend](https://github.com/GuilleAbril/fund-portfolio-bench-front) (Firebase Hosting).
Las dos están preparadas para responder: **solo se cambia el DNS en Cloudflare**, sin desplegar
nada. **Desde el 2026-12-15 apunta a la versión solo frontend.** Todos los registros, en *DNS only*
(nube gris):

| Nombre | Solo frontend (Firebase) | Esta web (Cloud Run) |
| --- | --- | --- |
| `@` | A `199.36.158.100`, y ningún AAAA | A `216.239.32.21`, `216.239.34.21`, `216.239.36.21`, `216.239.38.21` |
| `@` | — | AAAA `2001:4860:4802:32::15`, `…:34::15`, `…:36::15`, `…:38::15` |
| `www` | CNAME `fund-portfolio-bench-web.web.app` | CNAME `ghs.googlehosted.com` |

- Los registros TXT (`google-site-verification`, `hosting-site`, `_acme-challenge`) no se tocan.
- El cambio se nota en unos minutos (TTL de 5 min).
- **Para poder volver a Cloud Run**, conservar el servicio y los dos *domain mappings*. Su
  certificado caduca el 2027-03-06 y Google solo lo renueva si el dominio apunta aquí: después de
  esa fecha, al volver habrá un rato sin HTTPS mientras emite otro.
- Para saber cuál responde: `/health` devuelve `{"status":"ok"}` en Cloud Run y 404 en Firebase.

### Montaje en Cloud Run

```
www.fundportfoliobench.com   DNS en Cloudflare: CNAME www → ghs.googlehosted.com
fundportfoliobench.com       DNS en Cloudflare: 4 A + 4 AAAA de Google
   │  (todos DNS only, sin proxy)
   ▼
Cloud Run domain mapping (certificado HTTPS de Google) ──► servicio fund-portfolio-bench
```

- **Dominio y DNS**: Cloudflare Registrar (~10,5 $/año, renovación automática).
  Fuera de Terraform.
- **`www` y la raíz**: un *domain mapping* de Cloud Run para cada uno, gratis.
  Con Terraform, en `domains` (`terraform output domain_dns_records` muestra los
  registros DNS). A mano, con `deploy.ps1 domain -Project <proyecto>` (`www`, por
  defecto) y `-Domain fundportfoliobench.com` (raíz), o con `deploy.sh domain`.
  El script muestra también el estado del certificado. Requisitos:
  - El dominio verificado en Google Search Console **con la misma cuenta que usa
    `gcloud`** (registro TXT en Cloudflare). Con Terraform, la de
    `gcloud auth application-default login`.
  - Para los scripts, `gcloud components install beta`.
- Los registros deben ir **sin proxy** (nube gris):
  - Con proxy, Google no emite el certificado.
  - En España, las IPs de Cloudflare se bloquean durante los partidos de LaLiga.
    Por eso la raíz tampoco se redirige con Cloudflare.
- El código no depende del dominio (la API se llama con rutas relativas `/api`)
  y redesplegar no lo afecta, porque el mapeo apunta al servicio.
- El *domain mapping* está en *preview* y solo existe en algunas regiones
  ([lista](https://cloud.google.com/run/docs/mapping-custom-domains)). Si da
  problemas, la alternativa es Firebase Hosting con rewrite a Cloud Run.

Comprobar, con el dominio apuntando aquí:

```powershell
curl.exe -s https://www.fundportfoliobench.com/health   # {"status":"ok"}
curl.exe -s https://fundportfoliobench.com/health       # {"status":"ok"}
```

## 9. Problemas

| Síntoma | Qué hacer |
| --- | --- |
| `gcloud auth application-default login`: `cloud-platform scope is required but not consented` | Repetir y, en la página de Google, marcar las casillas de permisos (*Seleccionar todo*) |
| `terraform init`: `could not find default credentials` | Falta (o falló) `gcloud auth application-default login` |
| `terraform` no se reconoce tras instalarlo con winget | Abrir una terminal nueva (el PATH cambia solo en las nuevas) |
| `terraform plan` con recursos importados quiere cambiar o recrear algo | No apliques. Haz que el `.tf` coincida con lo real o añade el campo a `ignore_changes`, si lo pone Google y no se gestiona aquí. Ojo con los domain mappings: recrearlos corta el HTTPS hasta 24 h |
| `terraform apply`: `409 ... already exists` | Ese recurso existe pero no está en el estado: añade su bloque a `imports.tf` |
| *Deploy* en GitHub: `unauthorized_client` / `rejected by the attribute condition` | El job no viene de `main` o del environment `production`, o el repo no es el de `github_repository` |
| *Deploy* en GitHub: `Permission 'iam.serviceAccounts.getAccessToken' denied` | Falta el permiso de GitHub sobre `fpb-deployer` (`terraform apply` o `deploy.ps1 github`), o `GCP_DEPLOYER_SA` está mal |
| *Deploy* en GitHub: `denied: Permission ... artifactregistry` al hacer push | `ARTIFACT_REPOSITORY` o `GCP_REGION` no coinciden con el repositorio real |
| `deploy.ps1 app -Build cloud` falla por permisos en Cloud Build | Da a la cuenta de servicio de Compute el rol de builder: `$N = gcloud projects describe $PROJECT --format "value(projectNumber)"` y `gcloud projects add-iam-policy-binding $PROJECT --member "serviceAccount:$N-compute@developer.gserviceaccount.com" --role roles/run.builder` |
| En Artifact Registry salen 2-3 versiones por despliegue (sin etiqueta) | Imagen construida sin `--provenance=false`: Docker añade un índice y una *attestation*, y la limpieza "conservar 2" cuenta cada pieza |
| `docker push`: `unauthenticated` | `gcloud auth configure-docker us-east1-docker.pkg.dev` (lo hace el script) y `gcloud auth login` |
| La web carga pero sin fondos / error 500, y en los logs `403` o `Permission denied` de GCS | Falta el rol `roles/storage.objectViewer` de `fpb-web` en el bucket (§1) |
| `No se pudo descargar el SQLite de metadatos al arrancar` en los logs | Revisa `FPB_METADATA_DB_PATH` (`gcloud run services describe fund-portfolio-bench`) y que el fichero esté en el bucket |
| La web devuelve 5xx de golpe y la consola muestra un aviso de tope de gasto | Se ha alcanzado el tope de Cloud Run (§5): espera al mes siguiente o súbelo/quítalo en la consola |
| La primera visita tarda varios segundos | Arranque en frío. `min_instance_count = 1` lo evita, pero deja una instancia siempre encendida (deja de ser gratis) |
| `deploy.ps1 domain`: "Dominio no verificado" | La cuenta de `gcloud` (`gcloud auth list`) no ha verificado el dominio en Search Console (§8) |
| Error de certificado más de 24 h | Algún registro del dominio está con proxy: ponerlo en *DNS only* |
