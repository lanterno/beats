# The API's nine secrets, each in a Secret Manager secret of its own
# (terraform/README.md, "The API's Secrets"). Terraform manages the containers
# only, never a version: a value is added by hand with `gcloud secrets versions
# add`, so it is in no plan, no state and no tfvars. A
# google_secret_manager_secret_version fed from a variable would put the value
# back in the state and the tfvars, the two places it was moved out of.

locals {
  api_secrets = {
    db_dsn               = "beats-db-dsn"
    jwt_secret           = "beats-jwt-secret"
    anthropic_api_key    = "beats-anthropic-api-key"
    github_client_secret = "beats-github-client-secret"
    # Referenced only once var.mail_from is set (cloudrun.tf), after its first
    # version is added: a revision naming a secret without one cannot start.
    mail_smtp_url = "beats-mail-smtp-url"
    # The same, with var.second_factor_enabled. The control plane never has it: it
    # lifts a suspension without reading anybody's app.
    second_factor_key = "beats-second-factor-key"
    # The same, with var.oidc_redirect_uri: each sign-in provider with its client
    # secret, so the whole list is one.
    oidc_providers = "beats-oidc-providers"
    # The same, with var.google_health_client_id: that client's secret, and what the
    # tokens it brings are encrypted under.
    google_health_client_secret = "beats-google-health-client-secret"
    google_health_key           = "beats-google-health-key"
  }
}

resource "google_secret_manager_secret" "api" {
  for_each = local.api_secrets

  project   = var.project_id
  secret_id = each.value

  replication {
    auto {}
  }

  depends_on = [google_project_service.secretmanager]
}

# The API runs as an account of its own, not the Compute Engine default, which
# holds roles/editor: editor does not read secret payloads, and granting the
# default this would hand the secrets to everything else that runs as it. The
# API calls no Google API at runtime (the operator code that does runs under
# beats-operator), so this account reads its nine secrets and its image, and
# nothing else.
resource "google_service_account" "beats_api" {
  project      = var.project_id
  account_id   = "beats-api"
  display_name = "The API (beats-api)"
  description  = "Runs the public API. Reads its secrets and its image; never the Compute Engine default."
}

# Each secret to this account alone: no project-level secretAccessor, and no
# binding for the control plane's accounts, which read secrets of their own.
resource "google_secret_manager_secret_iam_member" "api_reader" {
  for_each = google_secret_manager_secret.api

  project   = var.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.beats_api.email}"
}
