variable "enable_pipeline_schedule" {
  description = "Schedule the cloud pipeline only after approval, a completed test run and a check of the billing account's three-job free allowance."
  type        = bool
  default     = false
}

variable "pipeline_schedule" {
  description = "Cron in the Europe/Paris time zone, once a week. The default is Sunday 04:00."
  type        = string
  default     = "0 4 * * 0"
}

locals {
  pipeline_schedule_job_name = "sla-pipeline-schedule"
}

resource "google_project_service" "pipeline_scheduler" {
  count              = var.enable_pipeline_schedule ? 1 : 0
  project            = var.project_id
  service            = "cloudscheduler.googleapis.com"
  disable_on_destroy = false
}

resource "google_service_account" "pipeline_scheduler" {
  count        = var.enable_pipeline_schedule ? 1 : 0
  project      = var.project_id
  account_id   = "sla-scheduler"
  display_name = "Space Launch Atlas pipeline scheduler"
  description  = "May only start the pipeline job."

  depends_on = [google_project_service.required]
}

resource "google_cloud_run_v2_job_iam_member" "pipeline_scheduler" {
  count    = var.enable_pipeline_schedule ? 1 : 0
  project  = var.project_id
  location = var.location
  name     = google_cloud_run_v2_job.worker[0].name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.pipeline_scheduler[0].email}"
}

resource "google_cloud_scheduler_job" "pipeline" {
  count            = var.enable_pipeline_schedule ? 1 : 0
  project          = var.project_id
  region           = var.location
  name             = local.pipeline_schedule_job_name
  description      = "Start the API-to-dashboard pipeline job."
  schedule         = var.pipeline_schedule
  time_zone        = "Europe/Paris"
  attempt_deadline = "180s"

  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.location}/jobs/${google_cloud_run_v2_job.worker[0].name}:run"

    oauth_token {
      service_account_email = google_service_account.pipeline_scheduler[0].email
    }
  }

  # A retry could start a second execution; the next scheduled time is soon enough.
  retry_config {
    retry_count = 0
  }

  depends_on = [
    google_project_service.pipeline_scheduler,
    google_cloud_run_v2_job_iam_member.pipeline_scheduler,
  ]
}
