<#
.SYNOPSIS
  Construye (Cloud Build) y despliega la web en Cloud Run. Sirve también para redesplegar.

.DESCRIPTION
  Requiere la preparación única de DEPLOY.md (APIs, bucket con los datos y la
  cuenta de servicio fpb-web con lectura del bucket). Límites de coste:
  escala a cero (min 0), CPU solo durante las peticiones y como mucho
  -MaxInstances instancias.

.EXAMPLE
  .\deploy\deploy.ps1 -Project mi-proyecto -Bucket mi-bucket
#>
param(
    [Parameter(Mandatory)] [string] $Project,
    [Parameter(Mandatory)] [string] $Bucket,
    [string] $Region = "us-east1",
    [string] $Service = "fund-portfolio-bench",
    [int] $MaxInstances = 2
)
$ErrorActionPreference = "Stop"

$root = Split-Path $PSScriptRoot -Parent
$serviceAccount = "fpb-web@$Project.iam.gserviceaccount.com"
$envVars = @(
    "FPB_DELTA_TABLE_PATH=gs://$Bucket/funds_total_return"
    "FPB_METADATA_DB_PATH=gs://$Bucket/metadata_funds.db"
) -join ","

# gcloud escribe el progreso por stderr: el fallo real se mira en $LASTEXITCODE.
$ErrorActionPreference = "Continue"
& gcloud run deploy $Service `
    --project $Project `
    --region $Region `
    --source $root `
    --allow-unauthenticated `
    --service-account $serviceAccount `
    --cpu 1 `
    --memory 1Gi `
    --min-instances 0 `
    --max-instances $MaxInstances `
    --concurrency 20 `
    --timeout 60 `
    --set-env-vars $envVars
if ($LASTEXITCODE -ne 0) { throw "gcloud run deploy ha fallado ($LASTEXITCODE)" }

& gcloud run services describe $Service --project $Project --region $Region --format "value(status.url)"
