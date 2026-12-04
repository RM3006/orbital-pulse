variable "enable_budget_alert" {
  description = "Manage the monthly budget alert as code. A budget made by hand must be imported first; see docs/operations.md."
  type        = bool
  default     = false
}

variable "billing_account_id" {
  description = "Billing account that owns the budget, like 000000-000000-000000. Never commit it: set TF_VAR_billing_account_id or use an ignored .auto.tfvars.json file."
  type        = string
  default     = ""

  validation {
    condition     = var.billing_account_id == "" || can(regex("^[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}$", var.billing_account_id))
    error_message = "Use the account ID in the form 000000-000000-000000."
  }
}

variable "monthly_budget_eur" {
  description = "Monthly budget for the whole billing account, in euros."
  type        = number
  default     = 5
}

variable "budget_alert_thresholds" {
  description = "Fractions of the budget that send an email on actual spend."
  type        = list(number)
  default     = [0.5, 0.9, 1.0, 1.5]
}

# Switched on by hand on 2026-12-02 to read the existing budget, so it is always declared.
resource "google_project_service" "billingbudgets" {
  project            = var.project_id
  service            = "billingbudgets.googleapis.com"
  disable_on_destroy = false
}

# Budget emails go to the billing account's administrators and users by default. A budget
# alerts; it does not stop spending.
resource "google_billing_budget" "monthly" {
  count           = var.enable_budget_alert ? 1 : 0
  billing_account = var.billing_account_id
  display_name    = "€${var.monthly_budget_eur} Monthly Budget Alert"

  budget_filter {
    calendar_period        = "MONTH"
    credit_types_treatment = "INCLUDE_ALL_CREDITS"
  }

  amount {
    specified_amount {
      currency_code = "EUR"
      units         = tostring(var.monthly_budget_eur)
    }
  }

  dynamic "threshold_rules" {
    for_each = var.budget_alert_thresholds
    content {
      threshold_percent = threshold_rules.value
    }
  }

  lifecycle {
    precondition {
      condition     = var.billing_account_id != ""
      error_message = "enable_budget_alert needs billing_account_id."
    }
  }

  depends_on = [google_project_service.billingbudgets]
}
