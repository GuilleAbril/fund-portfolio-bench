terraform {
  # >= 1.7: bloques import con for_each (imports.tf).
  required_version = ">= 1.7"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }

  # Estado en GCS. El bucket se crea a mano una sola vez (DEPLOY.md §1) y se
  # indica al iniciar: terraform init -backend-config="bucket=<bucket-del-estado>"
  backend "gcs" {
    prefix = "fund-portfolio-bench"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region

  # Sin la etiqueta goog-terraform-provisioned: los recursos importados no cambian.
  add_terraform_attribution_label = false
}
