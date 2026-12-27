# Production monitoring for lifepete.com: is it up, is the API fast and
# error-free, and who is being turned away. Nothing here pages anyone; it is
# for reading, in the Cloud Monitoring console.

locals {
  # The web app's host. Passkeys are bound to the web app's origin, so
  # var.webauthn_origin is where this configuration already names it.
  web_host = regex("^https://([^/:]+)", var.webauthn_origin)[0]

  # Cloud Run's own request log for the API: one entry per request, written
  # by Cloud Run, with httpRequest.status, .requestUrl, .latency and .remoteIp
  # (the caller's real address, which the API behind Cloud Run's proxy does
  # not see). Three of the four log-based metrics below read it, so the API
  # logs nothing extra for them.
  api_request_log = chomp(<<-EOT
    resource.type="cloud_run_revision"
    AND resource.labels.service_name="${var.api_service_name}"
    AND log_id("run.googleapis.com/requests")
  EOT
  )

  # The API's own stdout/stderr, where `logging.basicConfig` in
  # api/src/server.py writes. Two signals the request log cannot carry are
  # emitted here on purpose, each a line and nothing stored
  # (docs/backoffice.md § *Abuse*): which account a write limit refused, and
  # how big a restore was. The request log sees a 429 and a POST, not which
  # of them.
  api_app_log = chomp(<<-EOT
    resource.type="cloud_run_revision"
    AND resource.labels.service_name="${var.api_service_name}"
    AND (log_id("run.googleapis.com/stderr") OR log_id("run.googleapis.com/stdout"))
  EOT
  )

  # How a line of the API's own begins (`logging.basicConfig` there). The access
  # log is in the same stream and has each URL as it was asked for, so a metric
  # that looked for its word anywhere would count whoever puts it in one.
  api_own_line = "^[A-Z]+ beats[.][a-z_.]+: "
}

# Uptime checks run from every region Google probes from (six locations), once
# every five minutes each: 72 requests an hour per check. At one-minute checks
# the probes would be nearly a third of the API's traffic, and since /health
# answers in milliseconds they would pull down the latency the dashboard
# reports.

# The API. /health answers {"status": "healthy", ...} without touching
# MongoDB, so this says the service is up and reachable, not that the
# database is.
resource "google_monitoring_uptime_check_config" "api_health" {
  display_name = "${var.api_domain} /health"
  project      = var.project_id
  period       = "300s"
  timeout      = "10s"
  checker_type = "STATIC_IP_CHECKERS"

  # A failed check is logged with its reason (DNS, TLS, timeout, status).
  log_check_failures = true

  http_check {
    path           = "/health"
    port           = 443
    use_ssl        = true
    validate_ssl   = true
    request_method = "GET"

    accepted_response_status_codes {
      status_value = 200
    }
  }

  content_matchers {
    content = jsonencode("healthy") # a JSON value, as the JSON-path matcher reads it
    matcher = "MATCHES_JSON_PATH"

    json_path_matcher {
      json_path    = "$.status"
      json_matcher = "EXACT_MATCH"
    }
  }

  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = var.api_domain
    }
  }

  depends_on = [google_project_service.monitoring]
}

# The web app, through Cloudflare to Firebase Hosting. The page must hold the
# element React mounts into (ui/index.html): a 200 without it is not the app.
resource "google_monitoring_uptime_check_config" "web" {
  display_name = "${local.web_host} /"
  project      = var.project_id
  period       = "300s"
  timeout      = "10s"
  checker_type = "STATIC_IP_CHECKERS"

  log_check_failures = true

  http_check {
    path           = "/"
    port           = 443
    use_ssl        = true
    validate_ssl   = true
    request_method = "GET"

    accepted_response_status_codes {
      status_value = 200
    }
  }

  content_matchers {
    content = "<div id=\"root\"></div>"
    matcher = "CONTAINS_STRING"
  }

  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = local.web_host
    }
  }

  depends_on = [google_project_service.monitoring]
}

# Log-based metrics count from the moment they exist; they are not backfilled.

# Rejections: 401, 403 and 429 on the API's own paths, /api/. Almost every
# other 401 is a scanner probing for files (/.env, /phpinfo.php,
# /credentials.json), which the API answers 401 because they need a session:
# 6,607 of the 6,949 401s in the 30 days to 2026-10-30. Counted here, they
# would drown the rejections that mean something.
resource "google_logging_metric" "api_rejections" {
  name        = "${var.api_service_name}/rejections"
  project     = var.project_id
  description = "Requests under /api/ answered 401, 403 or 429, by status."
  filter = chomp(<<-EOT
    ${local.api_request_log}
    AND httpRequest.requestUrl=~"^https?://[^/]+/api/"
    AND (httpRequest.status=401 OR httpRequest.status=403 OR httpRequest.status=429)
  EOT
  )

  label_extractors = {
    status = "EXTRACT(httpRequest.status)"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} rejections"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key         = "status"
      value_type  = "STRING"
      description = "401, 403 or 429."
    }
  }

  depends_on = [google_project_service.logging]
}

# Every request to the routes that need no session (PUBLIC_PREFIXES in
# api/src/server.py): passkey sign-in and registration, single sign-on, a
# client's report link and a device's pairing code. /health is public too,
# but there is nothing to guess there. By route and status, because each
# route fails in its own way: a passkey sign-in that fails is a 401,
# while a report link or pairing code that does not exist is a 404, so
# guessing either would never show among the 401s. One through a provider is
# a 400: its code is the provider's to check, so nothing is guessed there.
# Past the per-address limit, any of them answers 429.
resource "google_logging_metric" "public_route_requests" {
  name        = "${var.api_service_name}/public_route_requests"
  project     = var.project_id
  description = "Requests to the API's public routes, by route and status."
  filter = chomp(<<-EOT
    ${local.api_request_log}
    AND httpRequest.requestUrl=~"^https?://[^/]+/api/(auth|reports|device/pair/exchange)(/|[?]|$)"
  EOT
  )

  label_extractors = {
    # auth/sso before auth: the first alternative that matches wins.
    route  = "REGEXP_EXTRACT(httpRequest.requestUrl, \"^https?://[^/]+/api/(auth/sso|auth|reports|device/pair/exchange)\")"
    status = "EXTRACT(httpRequest.status)"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} public-route requests"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key         = "route"
      value_type  = "STRING"
      description = "The route under /api/: auth, auth/sso, reports or device/pair/exchange."
    }

    labels {
      key         = "status"
      value_type  = "STRING"
      description = "The HTTP status of the response."
    }
  }

  depends_on = [google_project_service.logging]
}

# Accounts a per-account write limit refused (`WRITE_LIMIT_REFUSED` in
# api/src/beats/api/errors.py). The rejections metric above counts every 429
# under /api/, which is mostly the address-keyed auth doors under a scanner;
# this counts only the three write limits keyed on the account, which is the
# signal the control plane's Abuse page reads (docs/backoffice.md).
#
# The route is a label, the account is not: a label per account would be
# unbounded cardinality, and a count of one person's refusals kept for the
# metric's retention is the behavioural history the control plane does not
# keep. Which accounts, over a window, is the log query the page links to.
resource "google_logging_metric" "write_limit_refusals" {
  name        = "${var.api_service_name}/write_limit_refusals"
  project     = var.project_id
  description = "Writes refused by a per-account rate limit, by route."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}WRITE_LIMIT_REFUSED"
  EOT
  )

  label_extractors = {
    route = "REGEXP_EXTRACT(textPayload, \"route=([^ ]+)\")"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} write-limit refusals"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key         = "route"
      value_type  = "STRING"
      description = "The write route that refused: /api/beats/, /api/signals/..., /api/export/import."
    }
  }

  depends_on = [google_project_service.logging]
}

# Mail that was not taken (`MAIL_FAILED` in
# api/src/beats/infrastructure/mail.py): by what it was for and how it failed,
# never whose it was. Nothing sends mail until `mail_from` is set.
resource "google_logging_metric" "mail_failures" {
  name        = "${var.api_service_name}/mail_failures"
  project     = var.project_id
  description = "Mails the mail server did not take, by kind and reason."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}MAIL_FAILED"
  EOT
  )

  label_extractors = {
    kind   = "REGEXP_EXTRACT(textPayload, \"kind=([^ ]+)\")"
    reason = "REGEXP_EXTRACT(textPayload, \"reason=([^ ]+)\")"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} mail failures"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key         = "kind"
      value_type  = "STRING"
      description = "What the mail was for, such as sign_up."
    }

    labels {
      key         = "reason"
      value_type  = "STRING"
      description = "The exception's name, such as SMTPAuthenticationError."
    }
  }

  depends_on = [google_project_service.logging]
}

# The day's codes at half their ceiling (`MAIL_HALF_SPENT`, once a day) and
# over it (`MAIL_SPENT`, each one refused): api/src/beats/auth/email_codes.py.
# Over it, nobody can sign up, or sign in by email, until midnight UTC. The codes by
# which signed-in people confirm that it's them are counted apart (`CONFIRMS_SPENT`,
# the same file), and so are the day's notices of account changes (`NOTICES_SPENT`):
# api/src/beats/api/notices.py.
resource "google_logging_metric" "mail_ceiling" {
  name        = "${var.api_service_name}/mail_ceiling"
  project     = var.project_id
  description = "The day's mailed codes at half their ceiling, and codes and notices refused over theirs."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}(MAIL_HALF|MAIL|CONFIRMS|NOTICES)_SPENT"
  EOT
  )

  label_extractors = {
    reached = "REGEXP_EXTRACT(textPayload, \"(MAIL_HALF_SPENT|MAIL_SPENT|CONFIRMS_SPENT|NOTICES_SPENT)\")"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} mail ceiling"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key        = "reached"
      value_type = "STRING"
      # CONFIRMS_SPENT and NOTICES_SPENT too. Left as it is: a label's description can't change without
      # the metric being made again, and an alert on it can't be applied until
      # Monitoring has seen the new one.
      description = "MAIL_HALF_SPENT or MAIL_SPENT."
    }
  }

  depends_on = [google_project_service.logging]
}

# Authenticator apps whose secret no key opens (`SECOND_FACTOR_UNREADABLE` in
# api/src/beats/auth/second_factor.py), a line for each code typed: the key was
# lost, or a new one took its place instead of going in front.
resource "google_logging_metric" "second_factor_unreadable" {
  name        = "${var.api_service_name}/second_factor_unreadable"
  project     = var.project_id
  description = "Codes that could not be checked, because the key doesn't open the app's secret."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}SECOND_FACTOR_UNREADABLE"
  EOT
  )

  metric_descriptor {
    display_name = "${var.api_service_name} unreadable authenticator apps"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"
  }

  depends_on = [google_project_service.logging]
}

# How big the backups people restore and the other trackers' files they bring along are
# (`IMPORT_RECEIVED` in routers/export.py and time_import.py of api/src/beats/api) — the Abuse page's import sizes. A
# distribution rather than a count: one 400 MB restore is the thing to see,
# and a mean over a month would hide it. The buckets are powers of two from
# 1 KiB to about 1 GiB, which covers an empty account to one no backup
# should reach.
resource "google_logging_metric" "import_bytes" {
  name        = "${var.api_service_name}/import_bytes"
  project     = var.project_id
  description = "The size of each backup or other tracker's file imported, in bytes."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}IMPORT_RECEIVED"
  EOT
  )

  value_extractor = "REGEXP_EXTRACT(textPayload, \"bytes=([0-9]+)\")"

  metric_descriptor {
    display_name = "${var.api_service_name} import sizes"
    metric_kind  = "DELTA"
    value_type   = "DISTRIBUTION"
    unit         = "By"
  }

  bucket_options {
    exponential_buckets {
      num_finite_buckets = 20
      growth_factor      = 2
      scale              = 1024
    }
  }

  depends_on = [google_project_service.logging]
}

# One dashboard reading all of the above beside Cloud Run's own metrics:
# Monitoring > Dashboards in the Cloud console. Rates are per second whatever
# the time range, so a chart reads the same zoomed in or out.
#
# A tile in the first row or column leaves out yPos or xPos rather than
# saying 0: the API drops zero positions, and the provider would then see a
# change to the dashboard on every apply.
#
# The back office's live health (api/src/beats/operator/health.py) asks
# Monitoring some of the same questions: the uptime checks, the API's
# requests, 5xx and p95 latency, and write_limit_refusals by its metric name.
# Its filters are copied there, not read from here, so a filter or a metric
# name changed in this file is changed there too.
locals {
  api_metrics = "resource.type=\"cloud_run_revision\" AND resource.label.service_name=\"${var.api_service_name}\""
}

resource "google_monitoring_dashboard" "api" {
  project = var.project_id
  dashboard_json = jsonencode({
    displayName = "${var.api_service_name} and ${local.web_host}"
    mosaicLayout = {
      columns = 48
      tiles = [
        {
          width  = 48
          height = 7
          widget = {
            title = "Reading this dashboard"
            text = {
              format  = "MARKDOWN"
              content = <<-EOT
                Machines make most of the API's requests: the companion, the daemon and the wall clock poll it, and the uptime check calls `/health` 72 times an hour. The rejections leave out paths outside `/api/`, which are nearly all scanners probing for files.

                To see who is behind a spike, open the request log in Logs Explorer (`log_id("run.googleapis.com/requests")` on `${var.api_service_name}`): `httpRequest.remoteIp` is the caller's address.
              EOT
            }
          }
        },
        {
          yPos   = 7
          width  = 24
          height = 16
          widget = {
            title = "Requests per second, by response class"
            xyChart = {
              dataSets = [{
                plotType       = "STACKED_AREA"
                legendTemplate = "$${metric.labels.response_code_class}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/request_count\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_RATE"
                      crossSeriesReducer = "REDUCE_SUM"
                      groupByFields      = ["metric.label.response_code_class"]
                    }
                  }
                }
              }]
              yAxis = { label = "requests/s", scale = "LINEAR" }
            }
          }
        },
        {
          xPos   = 24
          yPos   = 7
          width  = 24
          height = 16
          widget = {
            title = "Share of requests answered 5xx"
            xyChart = {
              dataSets = [{
                plotType       = "LINE"
                legendTemplate = "5xx"
                timeSeriesQuery = {
                  timeSeriesFilterRatio = {
                    numerator = {
                      filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/request_count\" AND metric.label.response_code_class=\"5xx\""
                      aggregation = {
                        alignmentPeriod    = "60s"
                        perSeriesAligner   = "ALIGN_RATE"
                        crossSeriesReducer = "REDUCE_SUM"
                        groupByFields      = ["resource.label.service_name"]
                      }
                    }
                    denominator = {
                      filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/request_count\""
                      aggregation = {
                        alignmentPeriod    = "60s"
                        perSeriesAligner   = "ALIGN_RATE"
                        crossSeriesReducer = "REDUCE_SUM"
                        groupByFields      = ["resource.label.service_name"]
                      }
                    }
                  }
                }
              }]
              yAxis = { label = "share of requests", scale = "LINEAR" }
            }
          }
        },
        {
          yPos   = 23
          width  = 24
          height = 16
          widget = {
            title = "Request latency, percentiles"
            xyChart = {
              dataSets = [for p in [50, 95, 99] : {
                plotType       = "LINE"
                legendTemplate = "p${p}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/request_latencies\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_DELTA"
                      crossSeriesReducer = "REDUCE_PERCENTILE_${p}"
                      groupByFields      = ["resource.label.service_name"]
                    }
                  }
                }
              }]
              yAxis = { label = "ms", scale = "LINEAR" }
            }
          }
        },
        {
          xPos   = 24
          yPos   = 23
          width  = 24
          height = 16
          widget = {
            title = "Instances, by state"
            xyChart = {
              dataSets = [{
                plotType       = "STACKED_AREA"
                legendTemplate = "$${metric.labels.state}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/container/instance_count\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_MAX"
                      crossSeriesReducer = "REDUCE_SUM"
                      groupByFields      = ["metric.label.state"]
                    }
                  }
                }
              }]
              # The same variable that sets the service's maxScale (cloudrun.tf).
              thresholds = [{ label = "max instances", value = var.max_instances }]
              yAxis      = { label = "instances", scale = "LINEAR" }
            }
          }
        },
        {
          yPos   = 39
          width  = 24
          height = 16
          widget = {
            title = "Container startup latency: each point is a cold start"
            xyChart = {
              dataSets = [for p in [50, 99] : {
                plotType       = "LINE"
                legendTemplate = "p${p}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "${local.api_metrics} AND metric.type=\"run.googleapis.com/container/startup_latencies\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_DELTA"
                      crossSeriesReducer = "REDUCE_PERCENTILE_${p}"
                      groupByFields      = ["resource.label.service_name"]
                    }
                  }
                }
              }]
              yAxis = { label = "ms", scale = "LINEAR" }
            }
          }
        },
        {
          xPos   = 24
          yPos   = 39
          width  = 24
          height = 16
          widget = {
            title = "Uptime checks: share of probe locations passing"
            xyChart = {
              dataSets = [{
                plotType       = "LINE"
                legendTemplate = "$${resource.labels.host}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = join(" AND ", [
                      "resource.type=\"uptime_url\"",
                      "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\"",
                      "metric.label.check_id=one_of(\"${google_monitoring_uptime_check_config.api_health.uptime_check_id}\", \"${google_monitoring_uptime_check_config.web.uptime_check_id}\")",
                    ])
                    aggregation = {
                      alignmentPeriod    = "300s"
                      perSeriesAligner   = "ALIGN_FRACTION_TRUE"
                      crossSeriesReducer = "REDUCE_MEAN"
                      groupByFields      = ["resource.label.host"]
                    }
                  }
                }
              }]
              yAxis = { label = "share passing", scale = "LINEAR" }
            }
          }
        },
        {
          yPos   = 55
          width  = 24
          height = 16
          widget = {
            title = "Rejections under /api/ per second, by status"
            xyChart = {
              dataSets = [{
                plotType       = "STACKED_BAR"
                legendTemplate = "$${metric.labels.status}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.api_rejections.name}\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_RATE"
                      crossSeriesReducer = "REDUCE_SUM"
                      groupByFields      = ["metric.label.status"]
                    }
                  }
                }
              }]
              yAxis = { label = "requests/s", scale = "LINEAR" }
            }
          }
        },
        {
          xPos   = 24
          yPos   = 55
          width  = 24
          height = 16
          widget = {
            title = "Public routes per second, by route and status"
            xyChart = {
              dataSets = [{
                plotType       = "STACKED_BAR"
                legendTemplate = "$${metric.labels.route} $${metric.labels.status}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.public_route_requests.name}\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_RATE"
                      crossSeriesReducer = "REDUCE_SUM"
                      groupByFields      = ["metric.label.route", "metric.label.status"]
                    }
                  }
                }
              }]
              yAxis = { label = "requests/s", scale = "LINEAR" }
            }
          }
        },
        {
          yPos   = 71
          width  = 24
          height = 16
          widget = {
            title = "Writes refused by a per-account limit, by route"
            xyChart = {
              dataSets = [{
                plotType       = "STACKED_BAR"
                legendTemplate = "$${metric.labels.route}"
                timeSeriesQuery = {
                  timeSeriesFilter = {
                    filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.write_limit_refusals.name}\""
                    aggregation = {
                      alignmentPeriod    = "60s"
                      perSeriesAligner   = "ALIGN_RATE"
                      crossSeriesReducer = "REDUCE_SUM"
                      groupByFields      = ["metric.label.route"]
                    }
                  }
                }
              }]
              yAxis = { label = "refusals/s", scale = "LINEAR" }
            }
          }
        },
        {
          xPos   = 24
          yPos   = 71
          width  = 24
          height = 16
          widget = {
            title = "Sizes of imported files: backups and other trackers'"
            xyChart = {
              dataSets = [
                {
                  plotType       = "LINE"
                  legendTemplate = "p50"
                  timeSeriesQuery = {
                    timeSeriesFilter = {
                      filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.import_bytes.name}\""
                      aggregation = {
                        alignmentPeriod    = "3600s"
                        perSeriesAligner   = "ALIGN_PERCENTILE_50"
                        crossSeriesReducer = "REDUCE_MAX"
                      }
                    }
                  }
                },
                {
                  plotType       = "LINE"
                  legendTemplate = "p99"
                  timeSeriesQuery = {
                    timeSeriesFilter = {
                      filter = "resource.type=\"cloud_run_revision\" AND metric.type=\"logging.googleapis.com/user/${google_logging_metric.import_bytes.name}\""
                      aggregation = {
                        alignmentPeriod    = "3600s"
                        perSeriesAligner   = "ALIGN_PERCENTILE_99"
                        crossSeriesReducer = "REDUCE_MAX"
                      }
                    }
                  }
                },
              ]
              yAxis = { label = "bytes", scale = "LOG10" }
            }
          }
        },
      ]
    }
  })

  depends_on = [google_project_service.monitoring]
}

# A sign-in provider that refuses our own client (`SSO_CLIENT_REFUSED` in
# api/src/beats/auth/oidc.py): its secret ran out, most likely, and Microsoft's
# does within two years. Nobody gets in that way until it is replaced.
resource "google_logging_metric" "sso_client_refused" {
  name        = "${var.api_service_name}/sso_client_refused"
  project     = var.project_id
  description = "Sign-ins that failed because the provider refused this deployment's client."
  filter = chomp(<<-EOT
    ${local.api_app_log}
    AND textPayload=~"${local.api_own_line}SSO_CLIENT_REFUSED"
  EOT
  )

  label_extractors = {
    provider = "REGEXP_EXTRACT(textPayload, \"provider=([^ ]+)\")"
  }

  metric_descriptor {
    display_name = "${var.api_service_name} refused sign-in clients"
    metric_kind  = "DELTA"
    value_type   = "INT64"
    unit         = "1"

    labels {
      key         = "provider"
      value_type  = "STRING"
      description = "Its id in OIDC_PROVIDERS, such as microsoft."
    }
  }

  depends_on = [google_project_service.logging]
}
