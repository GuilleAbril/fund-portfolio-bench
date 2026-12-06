<#
.SYNOPSIS
  Mapea un dominio propio al servicio de Cloud Run (domain mapping) y muestra su estado.

.DESCRIPTION
  Contexto en DEPLOY.md §7. Requisitos:
    - El dominio raíz verificado en Google con la misma cuenta de gcloud
      (gcloud domains verify <dominio-raíz>).
    - El componente beta de gcloud (gcloud components install beta).
  Es idempotente: si el mapeo ya existe no lo crea otra vez, solo muestra los
  registros DNS que pide Google y el estado del certificado.

.EXAMPLE
  .\deploy\domain.ps1 -Project fund-portfolio-bench
.EXAMPLE
  .\deploy\domain.ps1 -Project fund-portfolio-bench -Domain www.otrodominio.com -Region europe-west1
#>
param(
    [Parameter(Mandatory)] [string] $Project,
    [string] $Domain = "www.fundportfoliobench.com",
    [string] $Region = "us-east1",
    [string] $Service = "fund-portfolio-bench"
)
# gcloud escribe el progreso por stderr: el fallo real se mira en $LASTEXITCODE.
$ErrorActionPreference = "Continue"
$common = @("--project", $Project, "--region", $Region)

# 1. El dominio (o uno de sus padres) debe estar verificado por la cuenta activa.
$verified = @(& gcloud domains list-user-verified --format "value(id)")
$ok = $verified | Where-Object { $Domain -eq $_ -or $Domain.EndsWith(".$_") }
if (-not $ok) {
    $root = ($Domain -split "\.")[-2..-1] -join "."
    throw "Dominio no verificado en Google para esta cuenta. Ejecuta: gcloud domains verify $root (DEPLOY.md §7)"
}

# 2. Crear el mapeo si no existe.
& gcloud beta run domain-mappings describe --domain $Domain @common --format "value(metadata.name)" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & gcloud beta run domain-mappings create --service $Service --domain $Domain @common
    if ($LASTEXITCODE -ne 0) { throw "No se pudo crear el mapeo de $Domain ($LASTEXITCODE)" }
} else {
    Write-Host "El mapeo de $Domain ya existe."
}

# 3. Registros DNS que hay que poner en Cloudflare (DNS only) y estado del certificado.
$mapping = (& gcloud beta run domain-mappings describe --domain $Domain @common --format json) -join "`n" | ConvertFrom-Json
Write-Host "`nRegistros DNS que pide Google (créalos en Cloudflare con proxy desactivado, 'DNS only'):"
$mapping.status.resourceRecords | Format-Table @{ l = "Tipo"; e = { $_.type } }, @{ l = "Nombre"; e = { if ($_.name) { $_.name } else { "@" } } }, @{ l = "Destino"; e = { $_.rrdata } } -AutoSize | Out-Host
Write-Host "Estado (listo cuando Ready y CertificateProvisioned son True; de 15 min a 24 h):"
$mapping.status.conditions | Format-Table @{ l = "Condición"; e = { $_.type } }, @{ l = "Estado"; e = { $_.status } }, @{ l = "Mensaje"; e = { $_.message } } -AutoSize -Wrap | Out-Host
