<#
.SYNOPSIS
  Infraestructura y despliegue a mano desde local, sin Terraform ni GitHub Actions
  (DEPLOY.md §4). Equivalente para Linux/macOS: deploy/deploy.sh.

.DESCRIPTION
  El primer argumento es el paso:
    infra   Preparación única, idempotente: APIs, bucket de datos, cuenta fpb-web
            con lectura del bucket y Artifact Registry con limpieza (2 imágenes).
    github  Identidad para GitHub Actions: Workload Identity + cuenta fpb-deployer.
            Imprime las variables que hay que poner en GitHub (DEPLOY.md §3.1).
    domain  Domain mapping de -Domain; muestra los registros DNS y el certificado.
    app     (por defecto) Construye la imagen y despliega una revisión nueva.
            -Build local: con Docker en este equipo y la sube (no gasta Cloud Build).
            -Build cloud: gcloud run deploy --source (construye Cloud Build).

  Los valores (CPU, memoria, instancias, cuentas...) son los de infra/: si
  cambias uno aquí, cámbialo también allí.

.EXAMPLE
  .\deploy\deploy.ps1 infra -Project mi-proyecto -Bucket mi-bucket
.EXAMPLE
  .\deploy\deploy.ps1 app -Project mi-proyecto -Bucket mi-bucket
.EXAMPLE
  .\deploy\deploy.ps1 app -Project mi-proyecto -Bucket mi-bucket -Build cloud
.EXAMPLE
  .\deploy\deploy.ps1 domain -Project mi-proyecto -Domain www.example.com
.EXAMPLE
  .\deploy\deploy.ps1 github -Project mi-proyecto
#>
param(
    [Parameter(Position = 0)] [ValidateSet("infra", "github", "domain", "app")] [string] $Step = "app",
    [Parameter(Mandatory)] [string] $Project,
    [string] $Bucket,
    [string] $Region = "us-east1",
    [string] $Service = "fund-portfolio-bench",
    [string] $Repository = "cloud-run-source-deploy",
    [int] $MaxInstances = 2,
    [ValidateSet("local", "cloud")] [string] $Build = "local",
    [string] $Domain = "www.fundportfoliobench.com",
    [string] $GitHubRepo   # propietario/nombre; por defecto, el del remoto origin
)
# gcloud escribe el progreso por stderr: el fallo real se mira en $LASTEXITCODE.
$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
$webSa = "fpb-web@$Project.iam.gserviceaccount.com"
$deployerSa = "fpb-deployer@$Project.iam.gserviceaccount.com"

function Invoke-Checked {
    # Ejecuta un comando (gcloud, docker...) y para si falla.
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "$exe $($rest -join ' ') ha fallado ($LASTEXITCODE)" }
}

function Test-Gcloud {
    # $true si el comando gcloud (normalmente un describe) termina bien.
    & gcloud @args *> $null
    return $LASTEXITCODE -eq 0
}

function Assert-Bucket {
    if (-not $Bucket) { throw "El paso '$Step' necesita -Bucket" }
}

switch ($Step) {
    "infra" {
        Assert-Bucket
        Write-Host "APIs..."
        Invoke-Checked gcloud services enable run.googleapis.com artifactregistry.googleapis.com `
            cloudbuild.googleapis.com storage.googleapis.com iam.googleapis.com iamcredentials.googleapis.com `
            --project $Project

        Write-Host "Bucket de datos gs://$Bucket (privado, sin soft delete)..."
        if (-not (Test-Gcloud storage buckets describe "gs://$Bucket" --project $Project)) {
            Invoke-Checked gcloud storage buckets create "gs://$Bucket" --project $Project --location $Region `
                --uniform-bucket-level-access --public-access-prevention --soft-delete-duration 0
        }

        Write-Host "Cuenta de servicio fpb-web, solo lectura del bucket..."
        if (-not (Test-Gcloud iam service-accounts describe $webSa --project $Project)) {
            Invoke-Checked gcloud iam service-accounts create fpb-web --project $Project `
                --display-name "Fund Portfolio Bench web (lectura de datos)"
        }
        Invoke-Checked gcloud storage buckets add-iam-policy-binding "gs://$Bucket" --project $Project `
            --member "serviceAccount:$webSa" --role roles/storage.objectViewer --format none

        Write-Host "Artifact Registry $Repository (se guardan las 2 últimas imágenes)..."
        if (-not (Test-Gcloud artifacts repositories describe $Repository --location $Region --project $Project)) {
            Invoke-Checked gcloud artifacts repositories create $Repository --project $Project --location $Region `
                --repository-format docker --description "Imagenes de Cloud Run (deploy --source)"
        }
        Invoke-Checked gcloud artifacts repositories set-cleanup-policies $Repository --project $Project `
            --location $Region --policy "$PSScriptRoot\artifact-cleanup-policy.json" --no-dry-run --format none

        Write-Host "`nListo. Siguiente: subir los datos (DEPLOY.md §2) y desplegar con el paso app."
    }

    "github" {
        if (-not $GitHubRepo) {
            $origin = (& git -C $root remote get-url origin)
            if ($origin -notmatch "github\.com[:/](.+?)(\.git)?$") { throw "Indica -GitHubRepo propietario/nombre" }
            $GitHubRepo = $Matches[1]
        }
        $number = (& gcloud projects describe $Project --format "value(projectNumber)")
        $pool = "projects/$number/locations/global/workloadIdentityPools/github"
        $condition = "assertion.repository == '$GitHubRepo' && assertion.ref == 'refs/heads/main' && assertion.environment == 'production'"
        $mapping = "google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.environment=assertion.environment"

        Write-Host "Workload Identity para $GitHubRepo (solo main + environment production)..."
        Invoke-Checked gcloud services enable sts.googleapis.com iamcredentials.googleapis.com --project $Project
        if (-not (Test-Gcloud iam workload-identity-pools describe github --location global --project $Project)) {
            Invoke-Checked gcloud iam workload-identity-pools create github --location global --project $Project `
                --display-name "GitHub Actions"
        }
        $providerArgs = @("fund-portfolio-bench", "--location", "global", "--workload-identity-pool", "github",
            "--project", $Project, "--attribute-mapping", $mapping, "--attribute-condition", $condition)
        if (Test-Gcloud iam workload-identity-pools providers describe fund-portfolio-bench `
                --location global --workload-identity-pool github --project $Project) {
            Invoke-Checked gcloud iam workload-identity-pools providers update-oidc @providerArgs
        } else {
            Invoke-Checked gcloud iam workload-identity-pools providers create-oidc @providerArgs `
                --display-name "GitHub fund-portfolio-bench" --issuer-uri "https://token.actions.githubusercontent.com"
        }

        Write-Host "Cuenta fpb-deployer: sube imágenes y crea revisiones; nada más..."
        if (-not (Test-Gcloud iam service-accounts describe $deployerSa --project $Project)) {
            Invoke-Checked gcloud iam service-accounts create fpb-deployer --project $Project `
                --display-name "Fund Portfolio Bench: despliegue desde GitHub Actions"
        }
        Invoke-Checked gcloud iam service-accounts add-iam-policy-binding $deployerSa --project $Project `
            --role roles/iam.workloadIdentityUser --format none `
            --member "principalSet://iam.googleapis.com/$pool/attribute.repository/$GitHubRepo"
        Invoke-Checked gcloud projects add-iam-policy-binding $Project --condition None --format none `
            --member "serviceAccount:$deployerSa" --role roles/run.developer
        Invoke-Checked gcloud iam service-accounts add-iam-policy-binding $webSa --project $Project --format none `
            --member "serviceAccount:$deployerSa" --role roles/iam.serviceAccountUser
        Invoke-Checked gcloud artifacts repositories add-iam-policy-binding $Repository --project $Project `
            --location $Region --member "serviceAccount:$deployerSa" --role roles/artifactregistry.writer --format none

        Write-Host "`nVariables del environment 'production' en GitHub (DEPLOY.md §3.1):"
        [ordered]@{
            GCP_PROJECT_ID                 = $Project
            GCP_REGION                     = $Region
            GCP_WORKLOAD_IDENTITY_PROVIDER = "$pool/providers/fund-portfolio-bench"
            GCP_DEPLOYER_SA                = $deployerSa
            CLOUD_RUN_SERVICE              = $Service
            ARTIFACT_REPOSITORY            = $Repository
        } | Format-Table -HideTableHeaders | Out-Host
    }

    "domain" {
        # Requisitos (DEPLOY.md §8): dominio raíz verificado en Google con la misma
        # cuenta de gcloud y el componente beta (gcloud components install beta).
        $common = @("--project", $Project, "--region", $Region)
        $verified = @(& gcloud domains list-user-verified --format "value(id)")
        $ok = $verified | Where-Object { $Domain -eq $_ -or $Domain.EndsWith(".$_") }
        if (-not $ok) {
            $rootDomain = ($Domain -split "\.")[-2..-1] -join "."
            throw "Dominio no verificado en Google para esta cuenta. Ejecuta: gcloud domains verify $rootDomain (DEPLOY.md §8)"
        }
        if (Test-Gcloud beta run domain-mappings describe --domain $Domain @common) {
            Write-Host "El mapeo de $Domain ya existe."
        } else {
            Invoke-Checked gcloud beta run domain-mappings create --service $Service --domain $Domain @common
        }
        $mapping = (& gcloud beta run domain-mappings describe --domain $Domain @common --format json) -join "`n" | ConvertFrom-Json
        Write-Host "`nRegistros DNS que pide Google (en Cloudflare con proxy desactivado, 'DNS only'):"
        $mapping.status.resourceRecords | Format-Table @{ l = "Tipo"; e = { $_.type } }, @{ l = "Nombre"; e = { if ($_.name) { $_.name } else { "@" } } }, @{ l = "Destino"; e = { $_.rrdata } } -AutoSize | Out-Host
        Write-Host "Estado (listo cuando Ready y CertificateProvisioned son True; de 15 min a 24 h):"
        $mapping.status.conditions | Format-Table @{ l = "Condición"; e = { $_.type } }, @{ l = "Estado"; e = { $_.status } }, @{ l = "Mensaje"; e = { $_.message } } -AutoSize -Wrap | Out-Host
    }

    "app" {
        Assert-Bucket
        $deployArgs = @(
            "run", "deploy", $Service, "--project", $Project, "--region", $Region,
            "--allow-unauthenticated", "--service-account", $webSa,
            "--cpu", "1", "--memory", "1Gi", "--cpu-throttling",
            "--min-instances", "0", "--max-instances", $MaxInstances,
            "--concurrency", "20", "--timeout", "60",
            "--set-env-vars", "FPB_DELTA_TABLE_PATH=gs://$Bucket/funds_total_return,FPB_METADATA_DB_PATH=gs://$Bucket/metadata_funds.db"
        )
        if ($Build -eq "cloud") {
            Invoke-Checked gcloud @deployArgs --source $root
        } else {
            # Etiqueta = commit; con cambios sin commitear, además la hora (no pisa otra imagen).
            $tag = (& git -C $root rev-parse --short HEAD)
            if (& git -C $root status --porcelain) { $tag += "-dirty-" + (Get-Date -Format "yyyyMMddHHmmss") }
            $image = "$Region-docker.pkg.dev/$Project/$Repository/${Service}:$tag"
            Invoke-Checked gcloud auth configure-docker "$Region-docker.pkg.dev" --quiet
            Invoke-Checked docker build --platform linux/amd64 --provenance=false -t $image $root
            Invoke-Checked docker push $image
            Invoke-Checked gcloud @deployArgs --image $image
        }
        & gcloud run services describe $Service --project $Project --region $Region --format "value(status.url)"
    }
}
