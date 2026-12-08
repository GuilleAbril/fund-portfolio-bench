variable "project_id" {
  description = "ID del proyecto de Google Cloud."
  type        = string
}

variable "region" {
  description = "Región de Cloud Run, del bucket de datos y de Artifact Registry."
  type        = string
  default     = "us-east1"
}

variable "data_bucket" {
  description = "Bucket con los datos (tabla Delta + SQLite). Terraform crea el bucket, no su contenido."
  type        = string
}

variable "service_name" {
  description = "Nombre del servicio de Cloud Run."
  type        = string
  default     = "fund-portfolio-bench"
}

variable "artifact_repository" {
  description = "Repositorio de Artifact Registry para las imágenes (nombre heredado de `gcloud run deploy --source`)."
  type        = string
  default     = "cloud-run-source-deploy"
}

variable "max_instances" {
  description = "Máximo de instancias de Cloud Run (límite de coste)."
  type        = number
  default     = 2
}

variable "initial_image" {
  description = "Imagen con la que se crea el servicio en un proyecto nuevo. Después la cambia cada despliegue y Terraform la ignora."
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "github_repository" {
  description = "Repositorio de GitHub (propietario/nombre) que puede desplegar desde la rama main."
  type        = string
}

variable "domains" {
  description = "Dominios propios mapeados al servicio (domain mapping de Cloud Run). Deben estar verificados en Google (DEPLOY.md §8)."
  type        = list(string)
  default     = []
}
