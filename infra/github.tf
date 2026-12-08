# Despliegue desde GitHub Actions sin claves: Workload Identity Federation.
# GitHub presenta un token OIDC y Google solo lo acepta si viene de este
# repositorio, de la rama main y del environment "production" (el que pide
# aprobación manual). Ni las PRs ni los forks pueden desplegar.

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  display_name              = "GitHub Actions"

  depends_on = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "fund-portfolio-bench"
  display_name                       = "GitHub fund-portfolio-bench"

  attribute_mapping = {
    "google.subject"        = "assertion.sub"
    "attribute.repository"  = "assertion.repository"
    "attribute.ref"         = "assertion.ref"
    "attribute.environment" = "assertion.environment"
  }
  attribute_condition = join(" && ", [
    "assertion.repository == '${var.github_repository}'",
    "assertion.ref == 'refs/heads/main'",
    "assertion.environment == 'production'",
  ])

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

# Cuenta con la que despliega GitHub: sube imágenes y cambia la revisión del
# servicio. No puede tocar IAM ni la infraestructura (eso es Terraform, en local).
resource "google_service_account" "deployer" {
  account_id   = "fpb-deployer"
  display_name = "Fund Portfolio Bench: despliegue desde GitHub Actions"
}

resource "google_service_account_iam_member" "github_uses_deployer" {
  service_account_id = google_service_account.deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repository}"
}

resource "google_project_iam_member" "deployer_run" {
  project = var.project_id
  role    = "roles/run.developer"
  member  = google_service_account.deployer.member
}

# Para crear revisiones que corren como fpb-web.
resource "google_service_account_iam_member" "deployer_acts_as_web" {
  service_account_id = google_service_account.web.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.deployer.member
}

resource "google_artifact_registry_repository_iam_member" "deployer_pushes" {
  location   = google_artifact_registry_repository.images.location
  repository = google_artifact_registry_repository.images.name
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.deployer.member
}
