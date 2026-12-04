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

run "alerts_and_budget_are_off_by_default" {
  command = plan

  assert {
    condition = (
      length(google_monitoring_notification_channel.owner_email) == 0 &&
      length(google_monitoring_alert_policy.pipeline_failed) == 0 &&
      length(google_monitoring_alert_policy.scheduler_failed) == 0 &&
      length(google_billing_budget.monthly) == 0
    )
    error_message = "Nothing is created for alerts or the budget unless asked."
  }
}

run "failed_executions_and_scheduler_errors_email_the_owner" {
  command = plan

  variables {
    enable_failure_alert     = true
    enable_pipeline_schedule = true
    notification_email       = "owner@example.invalid"
  }

  assert {
    condition = (
      google_monitoring_notification_channel.owner_email[0].type == "email" &&
      google_monitoring_notification_channel.owner_email[0].labels["email_address"] == "owner@example.invalid" &&
      strcontains(google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].filter, "run.googleapis.com/job/completed_execution_count") &&
      strcontains(google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].filter, "job_name=\"sla-pipeline\"") &&
      strcontains(google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].filter, "result=\"failed\"") &&
      google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].threshold_value == 0 &&
      google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].duration == "0s" &&
      google_monitoring_alert_policy.pipeline_failed[0].conditions[0].condition_threshold[0].evaluation_missing_data == null &&
      strcontains(google_monitoring_alert_policy.scheduler_failed[0].conditions[0].condition_matched_log[0].filter, "job_id=\"sla-pipeline-schedule\"") &&
      strcontains(google_monitoring_alert_policy.scheduler_failed[0].conditions[0].condition_matched_log[0].filter, "severity>=ERROR")
    )
    error_message = "Both alerts must watch this pipeline and reach the owner's email channel."
  }
}

run "the_scheduler_alert_needs_the_schedule" {
  command = plan

  variables {
    enable_failure_alert     = true
    enable_pipeline_schedule = false
    notification_email       = "owner@example.invalid"
  }

  assert {
    condition     = length(google_monitoring_alert_policy.pipeline_failed) == 1 && length(google_monitoring_alert_policy.scheduler_failed) == 0
    error_message = "Without a schedule there is no scheduler job to watch."
  }
}

run "an_alert_without_an_address_is_refused" {
  command = plan

  variables {
    enable_failure_alert = true
    notification_email   = ""
  }

  expect_failures = [google_monitoring_notification_channel.owner_email]
}

run "budget_matches_the_five_euro_budget_made_by_hand" {
  command = plan

  variables {
    enable_budget_alert = true
    billing_account_id  = "ABCDEF-123456-0A1B2C"
  }

  assert {
    condition = (
      google_billing_budget.monthly[0].display_name == "€5 Monthly Budget Alert" &&
      google_billing_budget.monthly[0].amount[0].specified_amount[0].currency_code == "EUR" &&
      google_billing_budget.monthly[0].amount[0].specified_amount[0].units == "5" &&
      google_billing_budget.monthly[0].budget_filter[0].calendar_period == "MONTH" &&
      [for rule in google_billing_budget.monthly[0].threshold_rules : rule.threshold_percent] == [0.5, 0.9, 1, 1.5]
    )
    error_message = "The code must describe the existing 5 euro monthly budget with its four thresholds."
  }
}

run "a_budget_without_an_account_is_refused" {
  command = plan

  variables {
    enable_budget_alert = true
    billing_account_id  = ""
  }

  expect_failures = [google_billing_budget.monthly]
}

run "a_malformed_billing_account_is_refused" {
  command = plan

  variables {
    billing_account_id = "not-an-account"
  }

  expect_failures = [var.billing_account_id]
}
