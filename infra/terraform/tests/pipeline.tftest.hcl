mock_provider "google" {}

# terraform test also loads the operator's ignored *.auto.tfvars.json, so every setting
# the pipeline files define is fixed here and a local file cannot change the result.
variables {
  project_id               = "atlas-test-project"
  location                 = "europe-west1"
  worker_image_uri         = "europe-west1-docker.pkg.dev/atlas-test-project/space-launch-atlas/ll2-worker:test"
  bigquery_free_tier_scope = "unknown"
  pipeline_publish         = false
  enable_pipeline_schedule = false
  enable_failure_alert     = false
  notification_email       = ""
  enable_budget_alert      = false
  billing_account_id       = ""
}

run "deployed_job_does_not_publish_or_run_by_itself" {
  command = plan

  variables {
    enable_pipeline_schedule = false
    pipeline_publish         = false
    bigquery_free_tier_scope = "unknown"
  }

  assert {
    condition = (
      google_cloud_run_v2_job.worker[0].name == "sla-pipeline" &&
      google_cloud_run_v2_job.worker[0].template[0].task_count == 1 &&
      google_cloud_run_v2_job.worker[0].template[0].template[0].max_retries == 0 &&
      google_cloud_run_v2_job.worker[0].template[0].template[0].timeout == "3600s" &&
      length(google_cloud_scheduler_job.pipeline) == 0 &&
      length(google_service_account.pipeline_scheduler) == 0
    )
    error_message = "The job must run one task without retries and stay unscheduled by default."
  }
}

run "schedule_can_only_start_the_job" {
  command = plan

  variables {
    enable_pipeline_schedule = true
  }

  assert {
    condition = (
      google_cloud_run_v2_job_iam_member.pipeline_scheduler[0].role == "roles/run.invoker" &&
      google_cloud_scheduler_job.pipeline[0].schedule == "0 4 * * 0" &&
      google_cloud_scheduler_job.pipeline[0].time_zone == "Europe/Paris" &&
      google_cloud_scheduler_job.pipeline[0].retry_config[0].retry_count == 0 &&
      google_cloud_scheduler_job.pipeline[0].http_target[0].uri ==
      "https://run.googleapis.com/v2/projects/atlas-test-project/locations/europe-west1/jobs/sla-pipeline:run"
    )
    error_message = "The schedule must start only the pipeline job, once per time, with its own identity."
  }
}
