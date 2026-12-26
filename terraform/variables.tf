# Google Cloud Configuration
variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP region to deploy to (e.g., us-central1, europe-west1)"
  type        = string
  default     = "us-central1"
}

# Service Configuration
variable "api_service_name" {
  description = "Name of the Cloud Run service"
  type        = string
  default     = "beats-api"
}

variable "container_port" {
  description = "Port the container listens on (Cloud Run sets PORT env var automatically)"
  type        = number
  default     = 8080
}

variable "cpu_limit" {
  description = "CPU limit per container instance"
  type        = string
  default     = "1000m"
}

variable "memory_limit" {
  description = "Memory limit per container instance"
  type        = string
  default     = "512Mi"
}

# One instance runs one event loop on one CPU, so a request that burns CPU
# stalls every request sharing the instance with it. At 80, a slow ledger read
# turned into timeouts for everything queued behind it (#390). At 16 the
# requests beyond it wait for a free slot or start another instance, up to
# max_instances. The companion's refresh sends about 25 requests within one
# second, so it reaches a second instance, which costs nothing while it idles
# (CPU is billed only during requests).
variable "container_concurrency" {
  description = "Maximum number of concurrent requests per container instance"
  type        = number
  default     = 16
}

variable "request_timeout_seconds" {
  description = "Request timeout in seconds"
  type        = number
  default     = 300
}

variable "min_instances" {
  description = "Minimum number of container instances to keep running"
  type        = number
  default     = 0
}

variable "max_instances" {
  description = "Maximum number of container instances"
  type        = number
  default     = 2
}

variable "allow_unauthenticated" {
  description = "Allow unauthenticated access to the service"
  type        = bool
  default     = true
}

# Container Image
variable "container_image_tag" {
  description = "Docker image tag to deploy (commit SHA or 'latest')"
  type        = string
  default     = "latest"
}

# Database Configuration. The connection string, the JWT secret, the Anthropic
# key and the GitHub OAuth secret are no variables: each is a Secret Manager
# secret the service reads by reference (secrets.tf).
variable "mongodb_database_name" {
  description = "MongoDB database name"
  type        = string
  default     = "beats"
}

# WebAuthn Configuration
variable "webauthn_rp_id" {
  description = "WebAuthn Relying Party ID (domain name, e.g., lifepete.com)"
  type        = string
  default     = "lifepete.com"
}

variable "webauthn_origin" {
  description = "WebAuthn expected origin (full URL, e.g., https://lifepete.com)"
  type        = string
  default     = "https://lifepete.com"
}

# GitHub OAuth Configuration
variable "github_client_id" {
  description = "GitHub OAuth App client ID for per-user integration"
  type        = string
  default     = ""
}

variable "github_redirect_uri" {
  description = "GitHub OAuth redirect URI"
  type        = string
  default     = "https://lifepete.com/settings?github=callback"
}

# AI Coach (Anthropic API)
variable "coach_model" {
  description = "Claude model ID for the AI coach"
  type        = string
  default     = "claude-sonnet-5-5"
}

variable "coach_monthly_budget_usd" {
  description = "Per-user monthly spend ceiling for coach LLM calls"
  type        = number
  default     = 10.0
}

# Custom Domain Configuration
variable "api_domain" {
  description = "Custom domain to attach to the Cloud Run service (e.g., api.lifepete.com)"
  type        = string
}

# Cloud Build Configuration
variable "github_owner" {
  description = "GitHub repository owner (username or organization)"
  type        = string
  default     = "lanterno"
}

variable "github_repo" {
  description = "GitHub repository name"
  type        = string
  default     = "beats"
}

variable "github_branch" {
  description = "GitHub branch to trigger builds on"
  type        = string
  default     = "main"
}

# Cloudflare Configuration
variable "cloudflare_api_token" {
  description = "Cloudflare API token for managing DNS records (required)"
  type        = string
  sensitive   = true
}

variable "cloudflare_zone_name" {
  description = "Cloudflare zone name (e.g., elghareeb.space)"
  type        = string
  default     = "elghareeb.space"
}

variable "dns_ttl" {
  description = "TTL for Cloudflare DNS records (in seconds). Use 1 for automatic."
  type        = number
  default     = 1
}

# Mail (cloudrun.tf)
variable "mail_from" {
  description = "The address the API's mail comes from, pete@mail.lifepete.com. Empty, the default, sends none. Set it only after beats-mail-smtp-url has a version (README, Mail)."
  type        = string
  default     = ""
}

variable "mail_reply_to" {
  description = "The address an answer to that mail goes to. mail_from has no mailbox, so without this answers bounce."
  type        = string
  default     = ""
}

# Authenticator apps (cloudrun.tf)
variable "second_factor_enabled" {
  description = "Whether the API has the key for authenticator apps, and so offers them. Set it only after beats-second-factor-key has a version, and never back once somebody has an app on: their codes would stop working (README, Authenticator apps)."
  type        = bool
  default     = false
}

# Signing in by email (cloudrun.tf)
variable "email_sign_in_enabled" {
  description = "Whether people can sign in, and make an account, by a code sent to their email address. Set it only with mail and authenticator apps on. Setting it back shuts out everybody whose only way in it is: the back office's People page counts them (README, Signing in by email)."
  type        = bool
  default     = false
}

# Google Health (cloudrun.tf)
variable "google_health_client_id" {
  description = "The OAuth client that reads Google Health, in a Google Cloud project of its own. Empty, the default, offers none. Set it only after beats-google-health-client-secret and beats-google-health-key each have a version (README, Google Health)."
  type        = string
  default     = ""
}

variable "google_health_redirect_uri" {
  description = "Where Google sends the browser back to, registered with that client exactly as written here."
  type        = string
  default     = "https://lifepete.com/settings?google-health=callback"
}

# Sign-in providers (cloudrun.tf)
variable "oidc_redirect_uri" {
  description = "The web app's address that a sign-in provider sends the browser back to, such as https://lifepete.com/auth/callback. Empty, the default, offers no provider. Set it only after beats-oidc-providers has a version (README, Sign-in providers)."
  type        = string
  default     = ""
}

# Alerts (alerts.tf)
variable "alert_email" {
  description = "Email address the production alerts are sent to (alerts.tf). No default: a deployment names its own."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be one email address."
  }
}


# ── The operator deployment (docs/backoffice.md step 2) ─────────────────

variable "operator_enabled" {
  description = "Whether the operator deployment's resources exist. Off until the hand-made prerequisites do (the README's Operator deployment section): the custom OAuth client for IAP, the narrow Atlas database user, and the first version of beats-operator-dsn."
  type        = bool
  default     = false
}

variable "operator_service_name" {
  description = "The operator Cloud Run service's name"
  type        = string
  default     = "beats-operator"
}

variable "operator_allowlist" {
  description = "Who may use the control plane, as the OPERATOR_ALLOWLIST JSON (sub, email, role). IAP's IAM binding says who reaches the app; this says what they may do."
  type        = string
  default     = "[]"
}

variable "operator_own_accounts" {
  description = "The owner's own accounts, as a JSON list of ids, which the back office's Results page leaves out of every figure. Set in the tfvars secret: this repository is public."
  type        = string
  default     = "[]"
}

variable "operator_domain" {
  description = "The back office's hostname: mapped to the operator service, pointed at it in Cloudflare, and the one origin its writes are accepted from."
  type        = string
  default     = "backoffice.lifepete.com"
}

# The Atlas cluster is resized by hand, not in Terraform, so its storage limit
# is said here, in the same edit as a change of tier. Atlas's free tier allows
# 0.5 GB of uncompressed documents plus their indexes, which its tier picker
# calls 512 MB. Null on a dedicated tier, which has no fixed ceiling.
variable "database_storage_limit_mb" {
  description = "The Atlas cluster's storage limit in MB of 1,048,576 bytes, counted as Atlas counts it: uncompressed documents plus indexes. The back office's Capacity page measures the database against it, and its queue has a row from 80%. Null for no limit."
  type        = number
  default     = 512
  nullable    = true
}
