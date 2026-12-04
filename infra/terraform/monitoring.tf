variable "enable_failure_alert" {
  description = "Email the owner when a pipeline execution fails or the scheduler cannot start it. Needs notification_email."
  type        = bool
  default     = false
}

variable "notification_email" {
  description = "Address for failure alerts. Never commit it: set it in the environment (TF_VAR_notification_email) or an ignored .auto.tfvars.json file."
  type        = string
  default     = ""
}

resource "google_project_service" "monitoring" {
  count              = var.enable_failure_alert ? 1 : 0
  project            = var.project_id
  service            = "monitoring.googleapis.com"
  disable_on_destroy = false
}

resource "google_monitoring_notification_channel" "owner_email" {
  count        = var.enable_failure_alert ? 1 : 0
  project      = var.project_id
  display_name = "Space Launch Atlas alerts"
  type         = "email"

  labels = {
    email_address = var.notification_email
  }

  lifecycle {
    precondition {
      condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.notification_email))
      error_message = "enable_failure_alert needs a valid notification_email."
    }
  }

  depends_on = [google_project_service.monitoring]
}

# A finished-with-failure execution: a timeout, a crash, or any non-zero exit code.
resource "google_monitoring_alert_policy" "pipeline_failed" {
  count        = var.enable_failure_alert ? 1 : 0
  project      = var.project_id
  display_name = "Space Launch Atlas: pipeline execution failed"
  combiner     = "OR"

  conditions {
    display_name = "A pipeline execution failed"

    condition_threshold {
      filter = join(" AND ", [
        "metric.type=\"run.googleapis.com/job/completed_execution_count\"",
        "resource.type=\"cloud_run_job\"",
        "resource.labels.job_name=\"${local.pipeline_job_name}\"",
        "metric.labels.result=\"failed\"",
      ])
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      # Google rejects evaluation_missing_data on a zero duration; the incident closes
      # itself after the auto_close time below instead.
      duration = "0s"

      aggregations {
        alignment_period   = "300s"
        per_series_aligner = "ALIGN_DELTA"
      }
    }
  }

  notification_channels = [google_monitoring_notification_channel.owner_email[0].id]

  alert_strategy {
    auto_close = "86400s"
  }

  documentation {
    mime_type = "text/markdown"
    content   = "The weekly pipeline execution failed. The dashboard keeps its last good release. Read the execution's log in Cloud Run, then follow *Operate and recover* in docs/operations.md before running it again."
  }

  depends_on = [google_project_service.monitoring]
}

# The execution never started, so the metric above would stay silent.
resource "google_monitoring_alert_policy" "scheduler_failed" {
  count        = var.enable_failure_alert && var.enable_pipeline_schedule ? 1 : 0
  project      = var.project_id
  display_name = "Space Launch Atlas: scheduler could not start the pipeline"
  combiner     = "OR"

  conditions {
    display_name = "The scheduler job logged an error"

    condition_matched_log {
      filter = join(" AND ", [
        "resource.type=\"cloud_scheduler_job\"",
        "resource.labels.job_id=\"${local.pipeline_schedule_job_name}\"",
        "severity>=ERROR",
      ])
    }
  }

  notification_channels = [google_monitoring_notification_channel.owner_email[0].id]

  alert_strategy {
    auto_close = "86400s"

    notification_rate_limit {
      period = "3600s"
    }
  }

  documentation {
    mime_type = "text/markdown"
    content   = "Cloud Scheduler could not start the weekly pipeline job. Nothing ran this week. Check the scheduler job's permission to start the Cloud Run job, then start a run by hand."
  }

  depends_on = [google_project_service.monitoring]
}
