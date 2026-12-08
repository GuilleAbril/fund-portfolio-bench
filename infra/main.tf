# Infraestructura de la web: APIs, datos, imágenes, servicio de Cloud Run y dominio.
# La identidad de GitHub Actions está en github.tf.

locals {
  apis = ["run", "artifactregistry", "cloudbuild", "storage", "iam", "iamcredentials", "sts"]
}

resource "google_project_service" "apis" {
  for_each = toset(local.apis)

  service            = "${each.key}.googleapis.com"
  disable_on_destroy = false
}

# --- Datos ------------------------------------------------------------------

# Privado, sin soft delete (no se paga por ficheros borrados). El contenido lo
# sube quien genera los datos (DEPLOY.md §2), nunca Terraform.
resource "google_storage_bucket" "data" {
  name                        = var.data_bucket
  location                    = upper(var.region)
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  soft_delete_policy {
    retention_duration_seconds = 0
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Identidad del servicio: solo puede leer el bucket de datos.
resource "google_service_account" "web" {
  account_id   = "fpb-web"
  display_name = "Fund Portfolio Bench web (lectura de datos)"
}

resource "google_storage_bucket_iam_member" "web_reads_data" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.web.member
}

# --- Imágenes ---------------------------------------------------------------

resource "google_artifact_registry_repository" "images" {
  location      = var.region
  repository_id = var.artifact_repository
  format        = "DOCKER"
  description   = "Imagenes de Cloud Run (deploy --source)"

  # Solo se guardan las 2 últimas imágenes (la actual y una para volver atrás).
  cleanup_policy_dry_run = false
  cleanup_policies {
    id     = "conservar-las-2-ultimas"
    action = "KEEP"
    most_recent_versions {
      keep_count = 2
    }
  }
  cleanup_policies {
    id     = "borrar-el-resto"
    action = "DELETE"
    condition {
      tag_state = "ANY"
    }
  }

  depends_on = [google_project_service.apis]
}

# --- Servicio ---------------------------------------------------------------

# Terraform manda en la configuración; la imagen la pone cada despliegue
# (GitHub Actions o deploy.ps1/.sh), por eso se ignora aquí.
resource "google_cloud_run_v2_service" "web" {
  name     = var.service_name
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account                  = google_service_account.web.email
    timeout                          = "60s"
    max_instance_request_concurrency = 20

    # Escala a cero: sin visitas no hay instancias ni coste.
    scaling {
      max_instance_count = var.max_instances
    }

    containers {
      image = var.initial_image

      env {
        name  = "FPB_DELTA_TABLE_PATH"
        value = "gs://${google_storage_bucket.data.name}/funds_total_return"
      }
      env {
        name  = "FPB_METADATA_DB_PATH"
        value = "gs://${google_storage_bucket.data.name}/metadata_funds.db"
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
        cpu_idle          = true # CPU solo durante las peticiones
        startup_cpu_boost = true
      }

      ports {
        name           = "http1"
        container_port = 8080
      }
    }
  }

  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
      build_config, # lo rellena `gcloud run deploy --source`
      # Tope a nivel de servicio puesto fuera de Terraform (consola). El que
      # limita es template.scaling.max_instance_count.
      scaling,
    ]
  }

  depends_on = [google_project_service.apis]
}

# Web pública, sin login.
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.web.name
  location = google_cloud_run_v2_service.web.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# --- Dominio propio ---------------------------------------------------------

# Los registros DNS que pide Google salen en el output domain_dns_records.
resource "google_cloud_run_domain_mapping" "domains" {
  for_each = toset(var.domains)

  name     = each.key
  location = var.region

  metadata {
    namespace = var.project_id
  }

  spec {
    route_name = google_cloud_run_v2_service.web.name
  }

  # Cualquier cambio en un mapeo lo recrea (y el certificado HTTPS tarda de
  # 15 min a 24 h en volver): se ignoran los campos que el API no devuelve.
  lifecycle {
    ignore_changes = [
      spec[0].certificate_mode,
      spec[0].force_override,
      metadata[0].annotations,
      metadata[0].labels,
    ]
  }
}
