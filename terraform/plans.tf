# The marketing and sales plan (docs/backoffice.md § The plan): one JSON
# file in a private bucket of its own, which the back office's Plan page
# reads. Written from the owner's computer with the owner's own sign-in, never
# by the operator's account, which may only read it. The repository is public,
# so the plan itself is never in it. Gated on operator_enabled like the rest
# of the control plane.

resource "google_storage_bucket" "plans" {
  count = var.operator_enabled ? 1 : 0

  project                     = var.project_id
  name                        = "${var.project_id}-plans"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  # Unlike the freeze and status buckets, what is in here exists nowhere else.
  force_destroy = false

  versioning {
    enabled = true
  }

  # An old version goes once it is a year old and a hundred newer ones exist.
  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 365
      num_newer_versions         = 100
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket_iam_member" "operator_plans_reader" {
  count = var.operator_enabled ? 1 : 0

  bucket = google_storage_bucket.plans[0].name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.beats_operator[0].email}"
}

# The owner's answers to the plan's steps, in a bucket apart, so that the
# operator's account can write these and never the plan. A step's id, the
# answer's key and the day; what the answer was about is in the plan.
resource "google_storage_bucket" "plan_answers" {
  count = var.operator_enabled ? 1 : 0

  project                     = var.project_id
  name                        = "${var.project_id}-plan-answers"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 365
      num_newer_versions         = 100
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket_iam_member" "operator_plan_answers_writer" {
  count = var.operator_enabled ? 1 : 0

  bucket = google_storage_bucket.plan_answers[0].name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.beats_operator[0].email}"
}
