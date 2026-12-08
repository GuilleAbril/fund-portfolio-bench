#!/usr/bin/env bash
# Infraestructura y despliegue a mano desde local, sin Terraform ni GitHub Actions
# (DEPLOY.md §4). Equivalente de deploy/deploy.ps1 para Linux/macOS (o Git Bash/WSL).
#
# Uso: deploy/deploy.sh <paso> --project <id> [opciones]
#
#   infra   Preparación única, idempotente: APIs, bucket de datos, cuenta fpb-web
#           con lectura del bucket y Artifact Registry con limpieza (2 imágenes).
#   github  Identidad para GitHub Actions: Workload Identity + cuenta fpb-deployer.
#           Imprime las variables que hay que poner en GitHub (DEPLOY.md §3.1).
#   domain  Domain mapping de --domain; muestra los registros DNS y el certificado.
#   app     Construye la imagen y despliega una revisión nueva.
#           --build local (por defecto): con Docker en este equipo y la sube.
#           --build cloud: gcloud run deploy --source (construye Cloud Build).
#
# Opciones: --bucket (infra y app), --region (us-east1), --service
# (fund-portfolio-bench), --repository (cloud-run-source-deploy),
# --max-instances (2), --build (local|cloud), --domain, --github-repo
# (propietario/nombre; por defecto, el del remoto origin).
#
# Los valores (CPU, memoria, instancias, cuentas...) son los de infra/: si
# cambias uno aquí, cámbialo también allí.
#
# Ejemplos:
#   deploy/deploy.sh infra  --project mi-proyecto --bucket mi-bucket
#   deploy/deploy.sh app    --project mi-proyecto --bucket mi-bucket
#   deploy/deploy.sh app    --project mi-proyecto --bucket mi-bucket --build cloud
#   deploy/deploy.sh domain --project mi-proyecto --domain www.example.com
#   deploy/deploy.sh github --project mi-proyecto
set -euo pipefail

step="${1:-}"
[[ "$step" =~ ^(infra|github|domain|app)$ ]] || { sed -n '2,28p' "$0"; exit 1; }
shift

project="" bucket="" region="us-east1" service="fund-portfolio-bench"
repository="cloud-run-source-deploy" max_instances=2 build="local"
domain="www.fundportfoliobench.com" github_repo=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) project="$2" ;;
    --bucket) bucket="$2" ;;
    --region) region="$2" ;;
    --service) service="$2" ;;
    --repository) repository="$2" ;;
    --max-instances) max_instances="$2" ;;
    --build) build="$2" ;;
    --domain) domain="$2" ;;
    --github-repo) github_repo="$2" ;;
    *) echo "Opción desconocida: $1" >&2; exit 1 ;;
  esac
  shift 2
done
[[ -n "$project" ]] || { echo "Falta --project" >&2; exit 1; }
[[ "$build" =~ ^(local|cloud)$ ]] || { echo "--build debe ser local o cloud" >&2; exit 1; }

root="$(cd "$(dirname "$0")/.." && pwd)"
web_sa="fpb-web@${project}.iam.gserviceaccount.com"
deployer_sa="fpb-deployer@${project}.iam.gserviceaccount.com"

need_bucket() { [[ -n "$bucket" ]] || { echo "El paso '$step' necesita --bucket" >&2; exit 1; }; }
exists() { "$@" >/dev/null 2>&1; }   # $? = 0 si el describe encuentra el recurso

case "$step" in
infra)
  need_bucket
  echo "APIs..."
  gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
    cloudbuild.googleapis.com storage.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
    --project "$project"

  echo "Bucket de datos gs://$bucket (privado, sin soft delete)..."
  exists gcloud storage buckets describe "gs://$bucket" --project "$project" ||
    gcloud storage buckets create "gs://$bucket" --project "$project" --location "$region" \
      --uniform-bucket-level-access --public-access-prevention --soft-delete-duration 0

  echo "Cuenta de servicio fpb-web, solo lectura del bucket..."
  exists gcloud iam service-accounts describe "$web_sa" --project "$project" ||
    gcloud iam service-accounts create fpb-web --project "$project" \
      --display-name "Fund Portfolio Bench web (lectura de datos)"
  gcloud storage buckets add-iam-policy-binding "gs://$bucket" --project "$project" \
    --member "serviceAccount:$web_sa" --role roles/storage.objectViewer --format none

  echo "Artifact Registry $repository (se guardan las 2 últimas imágenes)..."
  exists gcloud artifacts repositories describe "$repository" --location "$region" --project "$project" ||
    gcloud artifacts repositories create "$repository" --project "$project" --location "$region" \
      --repository-format docker --description "Imagenes de Cloud Run (deploy --source)"
  gcloud artifacts repositories set-cleanup-policies "$repository" --project "$project" \
    --location "$region" --policy "$root/deploy/artifact-cleanup-policy.json" --no-dry-run --format none

  echo
  echo "Listo. Siguiente: subir los datos (DEPLOY.md §2) y desplegar con el paso app."
  ;;

github)
  if [[ -z "$github_repo" ]]; then
    origin="$(git -C "$root" remote get-url origin)"
    [[ "$origin" =~ github\.com[:/](.+)$ ]] || { echo "Indica --github-repo propietario/nombre" >&2; exit 1; }
    github_repo="${BASH_REMATCH[1]%.git}"
  fi
  number="$(gcloud projects describe "$project" --format 'value(projectNumber)')"
  pool="projects/$number/locations/global/workloadIdentityPools/github"
  condition="assertion.repository == '$github_repo' && assertion.ref == 'refs/heads/main' && assertion.environment == 'production'"
  mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.environment=assertion.environment"

  echo "Workload Identity para $github_repo (solo main + environment production)..."
  gcloud services enable sts.googleapis.com iamcredentials.googleapis.com --project "$project"
  exists gcloud iam workload-identity-pools describe github --location global --project "$project" ||
    gcloud iam workload-identity-pools create github --location global --project "$project" \
      --display-name "GitHub Actions"
  provider_args=(fund-portfolio-bench --location global --workload-identity-pool github
    --project "$project" --attribute-mapping "$mapping" --attribute-condition "$condition")
  if exists gcloud iam workload-identity-pools providers describe fund-portfolio-bench \
      --location global --workload-identity-pool github --project "$project"; then
    gcloud iam workload-identity-pools providers update-oidc "${provider_args[@]}"
  else
    gcloud iam workload-identity-pools providers create-oidc "${provider_args[@]}" \
      --display-name "GitHub fund-portfolio-bench" --issuer-uri "https://token.actions.githubusercontent.com"
  fi

  echo "Cuenta fpb-deployer: sube imágenes y crea revisiones; nada más..."
  exists gcloud iam service-accounts describe "$deployer_sa" --project "$project" ||
    gcloud iam service-accounts create fpb-deployer --project "$project" \
      --display-name "Fund Portfolio Bench: despliegue desde GitHub Actions"
  gcloud iam service-accounts add-iam-policy-binding "$deployer_sa" --project "$project" \
    --role roles/iam.workloadIdentityUser --format none \
    --member "principalSet://iam.googleapis.com/$pool/attribute.repository/$github_repo"
  gcloud projects add-iam-policy-binding "$project" --condition None --format none \
    --member "serviceAccount:$deployer_sa" --role roles/run.developer
  gcloud iam service-accounts add-iam-policy-binding "$web_sa" --project "$project" --format none \
    --member "serviceAccount:$deployer_sa" --role roles/iam.serviceAccountUser
  gcloud artifacts repositories add-iam-policy-binding "$repository" --project "$project" \
    --location "$region" --member "serviceAccount:$deployer_sa" --role roles/artifactregistry.writer --format none

  cat <<EOF

Variables del environment 'production' en GitHub (DEPLOY.md §3.1):
  GCP_PROJECT_ID                  $project
  GCP_REGION                      $region
  GCP_WORKLOAD_IDENTITY_PROVIDER  $pool/providers/fund-portfolio-bench
  GCP_DEPLOYER_SA                 $deployer_sa
  CLOUD_RUN_SERVICE               $service
  ARTIFACT_REPOSITORY             $repository
EOF
  ;;

domain)
  # Requisitos (DEPLOY.md §8): dominio raíz verificado en Google con la misma
  # cuenta de gcloud y el componente beta (gcloud components install beta).
  common=(--project "$project" --region "$region")
  verified=0
  for d in $(gcloud domains list-user-verified --format 'value(id)'); do
    if [[ "$domain" == "$d" || "$domain" == *".$d" ]]; then verified=1; fi
  done
  if [[ $verified -eq 0 ]]; then
    root_domain="$(awk -F. '{print $(NF-1) "." $NF}' <<<"$domain")"
    echo "Dominio no verificado en Google para esta cuenta. Ejecuta: gcloud domains verify $root_domain (DEPLOY.md §8)" >&2
    exit 1
  fi
  if exists gcloud beta run domain-mappings describe --domain "$domain" "${common[@]}"; then
    echo "El mapeo de $domain ya existe."
  else
    gcloud beta run domain-mappings create --service "$service" --domain "$domain" "${common[@]}"
  fi
  echo
  echo "Registros DNS que pide Google (en Cloudflare con proxy desactivado, 'DNS only'; nombre vacío = @):"
  gcloud beta run domain-mappings describe --domain "$domain" "${common[@]}" \
    --flatten status.resourceRecords \
    --format 'table(status.resourceRecords.type:label=TIPO, status.resourceRecords.name:label=NOMBRE, status.resourceRecords.rrdata:label=DESTINO)'
  echo
  echo "Estado (listo cuando Ready y CertificateProvisioned son True; de 15 min a 24 h):"
  gcloud beta run domain-mappings describe --domain "$domain" "${common[@]}" \
    --flatten status.conditions \
    --format 'table(status.conditions.type:label=CONDICIÓN, status.conditions.status:label=ESTADO, status.conditions.message:label=MENSAJE)'
  ;;

app)
  need_bucket
  deploy_args=(run deploy "$service" --project "$project" --region "$region"
    --allow-unauthenticated --service-account "$web_sa"
    --cpu 1 --memory 1Gi --cpu-throttling
    --min-instances 0 --max-instances "$max_instances"
    --concurrency 20 --timeout 60
    --set-env-vars "FPB_DELTA_TABLE_PATH=gs://$bucket/funds_total_return,FPB_METADATA_DB_PATH=gs://$bucket/metadata_funds.db")
  if [[ "$build" == "cloud" ]]; then
    gcloud "${deploy_args[@]}" --source "$root"
  else
    # Etiqueta = commit; con cambios sin commitear, además la hora (no pisa otra imagen).
    tag="$(git -C "$root" rev-parse --short HEAD)"
    [[ -z "$(git -C "$root" status --porcelain)" ]] || tag="$tag-dirty-$(date +%Y%m%d%H%M%S)"
    image="$region-docker.pkg.dev/$project/$repository/$service:$tag"
    gcloud auth configure-docker "$region-docker.pkg.dev" --quiet
    docker build --platform linux/amd64 --provenance=false -t "$image" "$root"
    docker push "$image"
    gcloud "${deploy_args[@]}" --image "$image"
  fi
  gcloud run services describe "$service" --project "$project" --region "$region" --format 'value(status.url)'
  ;;
esac
