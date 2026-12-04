variable "bigquery_daily_query_limit_mib" {
  description = "Project-wide BigQuery on-demand query limit per day, in MiB. The default, 31457, is 0.03 TiB."
  type        = number
  default     = 31457

  validation {
    condition     = var.bigquery_daily_query_limit_mib >= 1024 && var.bigquery_daily_query_limit_mib <= 1048576
    error_message = "Use between 1,024 MiB and 1 TiB (1,048,576 MiB) a day; -1 would mean unlimited."
  }
}

# Google calls custom quotas approximate: this guards against runaway queries, and it does
# not guarantee a bill of zero. A quota preference cannot be deleted through the API.
resource "google_cloud_quotas_quota_preference" "bigquery_daily_queries" {
  parent   = "projects/${var.project_id}"
  name     = "bigquery-query-usage-per-day"
  service  = "bigquery.googleapis.com"
  quota_id = "QueryUsagePerDay"

  quota_config {
    preferred_value = var.bigquery_daily_query_limit_mib
  }

  # Cutting the default of 200 TiB a day to this value needs Google's confirmation.
  ignore_safety_checks = "QUOTA_DECREASE_PERCENTAGE_TOO_HIGH"

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.required]
}
