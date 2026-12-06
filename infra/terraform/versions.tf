terraform {
  required_version = ">= 1.13.1, < 2.0.0"

  # Versioned and locked state, created outside Terraform (decision 093). Backend blocks
  # cannot read variables. CI and the mocked tests use `init -backend=false`.
  backend "gcs" {
    bucket = "project-5584fea9-baf6-40ef-a9a-terraform-state"
    prefix = "space-launch-atlas"
  }

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 7.0.0, < 8.0.0"
    }
  }
}

provider "google" {
  project = var.project_id

  # The Cloud Quotas API refuses a user login unless the call names the project to bill.
  user_project_override = true
  billing_project       = var.project_id
}
