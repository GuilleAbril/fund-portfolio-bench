# Adopta los recursos que se crearon a mano (con gcloud o deploy.ps1/.sh infra)
# antes de existir este Terraform. Un import ya hecho no vuelve a hacer nada.
# En un proyecto nuevo, sin esos recursos, borra este fichero antes del primer plan.

import {
  for_each = toset(["run", "artifactregistry", "cloudbuild", "storage", "iam", "iamcredentials"])
  to       = google_project_service.apis[each.key]
  id       = "${var.project_id}/${each.key}.googleapis.com"
}

import {
  to = google_storage_bucket.data
  id = var.data_bucket
}

import {
  to = google_service_account.web
  id = "projects/${var.project_id}/serviceAccounts/fpb-web@${var.project_id}.iam.gserviceaccount.com"
}

import {
  to = google_storage_bucket_iam_member.web_reads_data
  id = "b/${var.data_bucket} roles/storage.objectViewer serviceAccount:fpb-web@${var.project_id}.iam.gserviceaccount.com"
}

import {
  to = google_artifact_registry_repository.images
  id = "projects/${var.project_id}/locations/${var.region}/repositories/${var.artifact_repository}"
}

import {
  to = google_cloud_run_v2_service.web
  id = "projects/${var.project_id}/locations/${var.region}/services/${var.service_name}"
}

import {
  to = google_cloud_run_v2_service_iam_member.public
  id = "projects/${var.project_id}/locations/${var.region}/services/${var.service_name} roles/run.invoker allUsers"
}

import {
  for_each = toset(var.domains)
  to       = google_cloud_run_domain_mapping.domains[each.key]
  id       = "locations/${var.region}/namespaces/${var.project_id}/domainmappings/${each.key}"
}
