# Cloudflare DNS Management
# API domain CNAME — points to Cloud Run's managed domain

data "cloudflare_zone" "zone" {
  count = var.cloudflare_api_token != "" && var.cloudflare_api_token != "your-cloudflare-api-token" ? 1 : 0
  filter = {
    name = var.cloudflare_zone_name
  }
}

# Provider 5 renamed cloudflare_record to cloudflare_dns_record and dropped
# allow_overwrite; an existing record is adopted with `terraform import`
# (README, "Cloudflare DNS Management"), not re-created.
resource "cloudflare_dns_record" "api_cname" {
  count   = var.cloudflare_api_token != "" && var.cloudflare_api_token != "your-cloudflare-api-token" ? 1 : 0
  zone_id = data.cloudflare_zone.zone[0].id
  name    = var.api_domain
  type    = "CNAME"
  content = "ghs.googlehosted.com"
  ttl     = var.dns_ttl
  # Must be DNS-only for Cloud Run domain mapping (both Cloudflare and Cloud Run
  # terminate SSL). It is also what FORWARDED_ALLOW_IPS in cloudrun.tf assumes:
  # Cloud Run's front end is the only proxy, so the right-most X-Forwarded-For
  # entry is the visitor. Proxied, it would be a Cloudflare edge, and every
  # visitor behind one edge would share a rate-limit bucket.
  proxied = false
}

# The back office's hostname, DNS-only because the domain mapping terminates
# TLS here too.
resource "cloudflare_dns_record" "operator_cname" {
  count   = var.operator_enabled && var.cloudflare_api_token != "" && var.cloudflare_api_token != "your-cloudflare-api-token" ? 1 : 0
  zone_id = data.cloudflare_zone.zone[0].id
  name    = var.operator_domain
  type    = "CNAME"
  content = "ghs.googlehosted.com"
  ttl     = var.dns_ttl
  proxied = false
}

# www leads to the site without it. Firebase Hosting does the redirect and holds the
# certificate (README, "DNS Configuration"), so there is no page of its own behind it.
resource "cloudflare_dns_record" "www_cname" {
  count   = var.cloudflare_api_token != "" && var.cloudflare_api_token != "your-cloudflare-api-token" ? 1 : 0
  zone_id = data.cloudflare_zone.zone[0].id
  name    = "www.${var.cloudflare_zone_name}"
  type    = "CNAME"
  content = "beats-476914.web.app"
  ttl     = var.dns_ttl
  proxied = false
}
