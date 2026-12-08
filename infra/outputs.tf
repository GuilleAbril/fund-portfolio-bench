output "service_url" {
  description = "URL de Cloud Run (*.run.app)."
  value       = google_cloud_run_v2_service.web.uri
}

output "image_repository" {
  description = "Prefijo de las imágenes en Artifact Registry."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "github_variables" {
  description = "Variables del environment production de GitHub (DEPLOY.md §3.1)."
  value = {
    GCP_PROJECT_ID                 = var.project_id
    GCP_REGION                     = var.region
    GCP_WORKLOAD_IDENTITY_PROVIDER = google_iam_workload_identity_pool_provider.github.name
    GCP_DEPLOYER_SA                = google_service_account.deployer.email
    CLOUD_RUN_SERVICE              = google_cloud_run_v2_service.web.name
    ARTIFACT_REPOSITORY            = google_artifact_registry_repository.images.repository_id
  }
}

output "domain_dns_records" {
  description = "Registros DNS que pide Google para cada dominio (en Cloudflare, DNS only)."
  value = {
    for domain, mapping in google_cloud_run_domain_mapping.domains :
    domain => [for r in mapping.status[0].resource_records : "${r.type} ${r.name == "" ? "@" : r.name} ${r.rrdata}"]
  }
}
