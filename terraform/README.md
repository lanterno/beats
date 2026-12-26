# Terraform Infrastructure for Beats

This Terraform configuration deploys:
- **Backend API**: FastAPI application on Cloud Run (accessible at `api.lifepete.com`)
- **DNS**: the Cloudflare records for both hostnames
- **Monitoring**: uptime checks on both hostnames, log-based metrics, a
  dashboard and email alerts — see [Monitoring](#monitoring)

It does **not** deploy the frontend. The SPA at `lifepete.com` is served by
Firebase Hosting and shipped by `.github/workflows/ui.yml` — see
[UI Deployment](#ui-deployment).

This is LifePete's one live deployment. The self-hosted stack
(`compose.selfhost.yml`) uses no cloud infrastructure at all. The repo-root
`CLAUDE.md` covers both.

## File Structure

The Terraform configuration is organized into logical modules for better maintainability:

- **`versions.tf`** - Terraform version requirements and provider versions
- **`.terraform.lock.hcl`** - The exact provider versions every apply uses, with their checksums for Linux and macOS. `versions.tf` gives the ranges; Renovate moves the lock within them, so a new provider reaches production as a commit rather than at the next `terraform init`. After changing a range, run `terraform init -upgrade` and commit the lock
- **`providers.tf`** - Provider configurations (Google Cloud, Cloudflare)
- **`locals.tf`** - Local values and computed variables
- **`variables.tf`** - Input variable definitions
- **`apis.tf`** - GCP API enablement (Cloud Build, Artifact Registry, Storage, Secret Manager, Monitoring, Logging)
- **`cloudbuild.tf`** - Cloud Build resources (service account, IAM, artifact registry, build triggers)
- **`cloudrun.tf`** - Cloud Run service, domain mapping, and IAM policies
- **`secrets.tf`** - The API's five Secret Manager secrets, its service account and the bindings between them
- **`cloudflare.tf`** - Cloudflare DNS record management (optional)
- **`monitoring.tf`** - Uptime checks, log-based metrics and the dashboard
- **`alerts.tf`** - Alert policies and the email channel they are sent to
- **`outputs.tf`** - Output values for accessing created resources

This modular structure makes it easier to:
- Find and modify specific infrastructure components
- Understand dependencies between resources
- Maintain and extend the configuration
- Review changes in version control

## GitHub Connection Setup (One-Time)

The Cloud Build trigger requires the GitHub repository to be connected to
Google Cloud Build. This is a one-time setup per repository.

The repo name is parameterized as `${var.github_owner}/${var.github_repo}`
(see [`variables.tf`](variables.tf)) — defaults to `lanterno/beats`. The
single trigger this stack defines (`${var.api_service_name}-build` in
[`cloudbuild.tf`](cloudbuild.tf)) builds the API Docker image, pushes it
to Artifact Registry, and runs `terraform apply` to deploy to Cloud Run
(one build at a time; see [How a Deploy Runs](#how-a-deploy-runs)).

The UI is **not** built by Cloud Build — it ships from GitHub Actions to
Firebase Hosting (see "UI Deployment" below). So there's only one repo to
connect.

1. **Go to Cloud Build Triggers in the GCP Console:**
   - [Cloud Build Triggers](https://console.cloud.google.com/cloud-build/triggers?project=beats-476914)

2. **Connect the repository:**
   - Click "Connect Repository" or "Create Trigger"
   - Select "GitHub (Cloud Build GitHub App)"
   - Authenticate with GitHub
   - Select `lanterno/beats` (or whatever `github_owner/github_repo`
     you've set in `terraform.tfvars`)
   - Click "Connect"

3. **Verify:**
   - The trigger defined in Terraform now wires up automatically.
   - The connection persists — you only do this once per repo.

**Note:** After the GitHub connection, run `terraform apply` again so the
trigger's `repo_name` reference resolves cleanly.

## How a Deploy Runs

Each build runs [`api/cloudbuild.yaml`](../api/cloudbuild.yaml): build the
image, push it tagged with the commit and `latest`, fetch `terraform.tfvars`
from Secret Manager, then deploy. Every push to `main` touching `api/**` or
`terraform/**` starts a build, so merges seconds apart run side by side. The
steps up to the tfvars fetch run in parallel across builds; **the deploy runs
one build at a time**, in three steps, with the logic in
[`api/scripts/deploy_lock.sh`](../api/scripts/deploy_lock.sh):

1. **`deploy-lock`** takes a mutex, the object
   `gs://beats-476914-terraform-state/beats/deploy.lock` (beside Terraform's
   own `default.tflock`). It is created only if absent, so one build holds it
   while the others poll every ten seconds, for up to 45 minutes. It names the
   build and commit that hold it and when they took it. A live deploy can
   hold it for nearly half an hour (five minutes of `-lock-timeout`, then the
   provider's 20-minute timeout on the Cloud Run service), so only one older
   than 40 minutes is presumed left by a build killed mid-deploy; the next
   waiter deletes it and carries on.
2. Holding the mutex, the same step reads which commit the Cloud Run service
   serves: the commit tag of its image or, when the newest revision never
   became ready and traffic stayed on an older one, the commit tag Artifact
   Registry has on that revision's image digest. It compares that commit with
   this build's in a fresh clone of the repo. If the live commit already
   contains this one, a newer build has deployed first, and this build **skips
   the apply and succeeds without deploying**; its log names the live commit.
   In every other case it applies: a newer commit, the same commit (a
   deliberate re-run re-applies the configuration), or a live image it cannot
   place (`latest`, a commit not in the repo, a digest with no single commit
   tag, no service yet).
3. **`terraform-apply`** runs `terraform apply`, or skips it as decided, and
   **`deploy-unlock`** releases the mutex, then fails the build if the apply
   failed. The release deletes the mutex only if it is still the one this
   build created.

A build fails without deploying when the guard cannot tell what to do: it
waited 45 minutes without getting the mutex, this build's commit is not in the
repo, or the service, a revision, the registry or the clone cannot be read
(each is tried three times first). It also fails when it cannot release the
mutex, so a lock left behind is never a green build.

Terraform's own state lock is not the queue. Waiting on it would hand it to
whichever build asked next, so an older build could apply after a newer one
and put the older image back. The check has to happen under a lock that also
covers the apply, which is what the mutex is. `-lock-timeout=5m` on the apply
is for a person running Terraform from a workstation at the same moment.

### A stuck deploy lock

A build that dies holding the mutex delays the next deploy by up to 40
minutes, after which the next waiting build breaks it. To clear it at once,
first check no build is deploying
(`gcloud builds list --project=beats-476914 --ongoing`):

```bash
gcloud storage cat gs://beats-476914-terraform-state/beats/deploy.lock   # who holds it
gcloud storage objects describe gs://beats-476914-terraform-state/beats/deploy.lock \
  --format='value(creation_time)'                                        # since when
gcloud storage rm gs://beats-476914-terraform-state/beats/deploy.lock
```

A build that died inside `terraform-apply` (cancelled, or stopped by the
build timeout) can also leave Terraform's own state lock,
`beats/default.tflock`, which never expires. Every later build then waits out
`-lock-timeout` and fails with "Error acquiring the state lock". Once you are
sure no apply is running, clear it from `terraform/` with
`terraform force-unlock <LOCK_ID>`; the ID is in that error, or in
`gcloud storage cat gs://beats-476914-terraform-state/beats/default.tflock`.

## Rerunning Builds

A re-run of the live commit re-applies it. A re-run of an older commit, one
the live commit already contains, succeeds without deploying: **re-running an
old build does not roll the API back.** To roll back, revert on `main`
(`git revert`, merged like any change: a new commit, which the guard
deploys), or apply a known-good image from a workstation once no build is
deploying, `terraform apply -var="container_image_tag=<good sha>"` from
`terraform/`. The next push to `main` deploys over a workstation apply.

**No API from before 2026-12-16 can be gone back to.** It builds a unique index on
`users.email` as it starts, which fails once two accounts carry one address
(docs/account-controls.md, *Addresses*). A revert has to leave that index's change
in `api/src/beats/infrastructure/database.py` standing.

That holds for commits that carry the guard. A build runs the
`api/cloudbuild.yaml` of its own commit, so re-running the build of a commit
from before it runs the old pipeline, which applies that commit's
image whatever is live: a rollback, without a lock.

While Terraform manages the Cloud Build trigger configuration, it doesn't directly rerun builds. Here are your options:

### Option 1: Manual Trigger via gcloud CLI (Recommended)

1. Get the trigger ID from Terraform outputs:
```bash
cd terraform
terraform output cloud_build_trigger_id
```

2. Trigger the build manually:
```bash
gcloud builds triggers run <TRIGGER_ID> \
  --project=beats-476914 \
  --branch=main
```

Or use the trigger name directly:
```bash
gcloud builds triggers run beats-api-build \
  --project=beats-476914 \
  --branch=main
```

### Option 2: Push to GitHub

The trigger is configured to automatically run on pushes to the `main` branch. Simply push any commit:
```bash
git push origin main
```

**Important:** Make sure you've completed the GitHub Connection Setup (see above) before pushing. If the connection isn't established, triggers won't fire automatically.

### Option 3: View Build History

Check recent builds:
```bash
gcloud builds list --project=beats-476914 --limit=10
```

Or use the Makefile:
```bash
make build-status
```

### Option 4: View Build Logs in Terminal

**View logs for the latest build:**
```bash
make build-logs
```

**Stream logs in real-time (follow mode):**
```bash
make build-logs-follow
```

**View logs for a specific build ID:**
```bash
make build-logs-id BUILD_ID=<build-id>
# Example:
make build-logs-id BUILD_ID=7b0567e9-b97c-402b-956d-e41fc0c5d9ee
```

**Using gcloud directly:**
```bash
# Get build ID from status
BUILD_ID=$(gcloud builds list --project=beats-476914 --limit=1 --format="value(id)")

# View logs
gcloud builds log $BUILD_ID --project=beats-476914

# Stream logs (real-time)
gcloud builds log $BUILD_ID --project=beats-476914 --stream
```

### Option 5: Trigger via Cloud Console

1. Go to [Cloud Build Triggers](https://console.cloud.google.com/cloud-build/triggers)
2. Find your trigger (`beats-api-build`)
3. Click "Run" → Select branch → "Run"

## Monitoring

[`monitoring.tf`](monitoring.tf) watches the live deployment from Cloud
Monitoring, read in the Cloud console of project `beats-476914`, and
[`alerts.tf`](alerts.tf) emails `alert_email` when something it watches goes
wrong.

- **Uptime checks** (Monitoring → Uptime checks). `https://api.lifepete.com/health`
  must answer `"status": "healthy"`, and `https://lifepete.com/` must hold the
  `<div id="root">` React mounts into. Each runs from Google's six probe
  locations every five minutes, and a failure is logged with its reason.
  `/health` does not touch MongoDB, so a pass says the API is up, not that its
  database is.
- **Log-based metrics** (Logging → Log-based metrics), built from Cloud Run's
  own request log, so the API logs nothing for them. They count from the apply
  that created them; nothing is backfilled.
  - `beats-api/rejections`: 401, 403 and 429 under `/api/`, by status. Paths
    outside `/api/` are left out: nearly all of their 401s are scanners probing
    for files.
  - `beats-api/public_route_requests`: every request to the routes that need no
    session (`/api/auth`, `/api/auth/sso`, `/api/reports`,
    `/api/device/pair/exchange`), by route and status. A guessed report link or
    pairing code fails with 404, not 401, so guessing shows here.
- **Dashboard** (Monitoring → Dashboards → *beats-api and lifepete.com*):
  requests per second by response class, the share answered 5xx, latency
  p50/p95/p99, instances against `max_instances`, cold-start latency, the
  uptime checks, and both log-based metrics.

To find who is behind a spike, query the request log in Logs Explorer, and
read `httpRequest.remoteIp`, the caller's address:

```
resource.type="cloud_run_revision"
resource.labels.service_name="beats-api"
log_id("run.googleapis.com/requests")
httpRequest.status=401
```

### Alerts

Every alert is emailed to `alert_email`, a required variable with no default:
the tfvars secret must name it, or every apply, and so every API deploy, fails.
The thresholds were set against the traffic of late October 2026 so that none
fires on an ordinary day; the comment on each in `alerts.tf` says what it
would have done then.

| Alert | Fires when |
|-------|------------|
| Uptime check failing | either check fails from more than one probe location |
| 5xx | over 2% of requests in five minutes answer 5xx, and at least three do |
| Latency | p95 over ten minutes is above 5 s |
| Instances at the maximum | a revision's active instances sit at `max_instances` for ten minutes |
| Public-route failures | more than 20 401s, 403s, 404s or 429s on one public route in ten minutes |
| Rejections | more than 200 401s, 403s and 429s under `/api/` in ten minutes |
| Mail is failing | the mail server did not take a mail, be it one dead mailbox |
| An authenticator app can't be read | a code was typed and no key opens the app's secret |
| The day's mail is running out | half of the day's codes are sent, or a code or a notice was refused over its ceiling |

The latency target is 2 s, but the API is over that in about 13% of ten-minute
windows today, so the alert sits at 5 s until the slow routes are fixed.

An alert on a log-based metric can only be created once Cloud Monitoring sees
the metric, up to ten minutes after the metric is made. A new log-based metric
and an alert on it therefore go out in separate deploys.

---

## UI Deployment

**Terraform does not deploy the UI.** It owns the API on Cloud Run and the
DNS records; the SPA is served by **Firebase Hosting**, configured in
`ui/firebase.json` and `ui/.firebaserc` (project `beats-476914`).

Deployment is automatic: the `deploy` job in `.github/workflows/ui.yml` runs
on every push to `main` that touches `ui/**`, builds with
`VITE_API_URL=https://api.lifepete.com`, and publishes to the `live` channel
using the `FIREBASE_SERVICE_ACCOUNT` secret, and `IMPRINT_NAME` and `IMPRINT_ADDRESS`
for the imprint (`scripts/gen_pages.py`). There is nothing to run by hand.

To publish from a workstation in an emergency:

```bash
cd ui
VITE_API_URL=https://api.lifepete.com pnpm build
npx firebase-tools deploy --only hosting
```

A site published so has no imprint, no visitor counter and no status banner: run the
workflow by hand (`gh workflow run ui.yml`) as soon as it works again.

### DNS Configuration

- **API Domain**: `api.lifepete.com` → the CNAME Terraform manages in Cloudflare.
- **UI Domain**: `lifepete.com` → Firebase Hosting's, not Terraform's. Set up
  with the site, in the Firebase console, and proxied by Cloudflare, which
  PRIVACY.md (*The website*) says: a change to that is a change there too.

- **www**: `www.lifepete.com` → a CNAME of Terraform's (`cloudflare.tf`) to Firebase
  Hosting, where it is a custom domain made by hand with `redirectTarget: lifepete.com`
  (`customDomains` of the Hosting API). It answers 301 with the same path. The daily
  Shop Window workflow checks it.

See the Cloudflare DNS Management section below for the records this
configuration owns.

See `../ui/README.md` for more detailed deployment instructions.

## Cloudflare DNS Management

Terraform manages the API subdomain's record in Cloudflare, so it is not created by hand. The apex belongs to Firebase Hosting.

### Setup

1. **Create a Cloudflare API Token:**
   - Go to [Cloudflare Dashboard](https://dash.cloudflare.com/profile/api-tokens)
   - Click "Create Token"
   - Use "Edit zone DNS" template or create a custom token with:
     - Permissions: `Zone.DNS:Edit`
     - Zone Resources: `Include: Specific zone: <your-zone>`
   - Copy the generated token

2. **Configure Cloudflare in Terraform:**
   Add the required variable to your `terraform.tfvars`:
   ```hcl
   cloudflare_api_token  = "your-cloudflare-api-token"
   cloudflare_zone_name  = "elghareeb.space"  # Optional: auto-detected from api_domain
   dns_ttl               = 1     # Use 1 for automatic TTL
   ```

3. **Apply the configuration:**
   ```bash
   terraform plan
   terraform apply
   ```

Terraform creates these records, all DNS-only, and no others (`cloudflare.tf`):
- a CNAME for `api.lifepete.com` → `ghs.googlehosted.com` (Cloud Run's domain
  mapping), and one for the back office where `operator_enabled` is set;
- a CNAME for `www.lifepete.com` → Firebase Hosting, which redirects it.

**The apex is not Terraform's.** `lifepete.com` serves the SPA from Firebase
Hosting, which owns that DNS; no `.tf` file declares an A record, and there is
no load balancer in this configuration. A README bullet said otherwise (#387).

### Moving to provider 5

Cloudflare's provider 5 renamed `cloudflare_record` to `cloudflare_dns_record`, and
Terraform cannot move state between resource types. A state written under provider 4
still holds the CNAME under the old name, so the first apply would try to create it
again and Cloudflare would refuse the duplicate. Adopt the record instead, once:

```bash
terraform state rm 'cloudflare_record.api_cname[0]'
terraform import 'cloudflare_dns_record.api_cname[0]' <zone_id>/<record_id>
```

The zone id is the `cloudflare_zone_id` output and the record id is
`cloudflare_api_cname_record`, both readable from the old state before the `rm`
(`terraform output`). A plan afterwards should show no change to the record.

### Configuration Options

- `cloudflare_api_token`: Your Cloudflare API token (required, sensitive)
- `cloudflare_zone_name`: Your Cloudflare zone name (optional, auto-detected from `api_domain`)
- `dns_ttl`: DNS record TTL in seconds (default: `1` for automatic)
- `api_domain`: the name this record is for, and `API_ORIGIN` on the API (`cloudrun.tf`),
  the address an assistant that signs in is told ([docs/mcp.md](../docs/mcp.md)). Changing
  it disconnects every assistant, since each was given the old address

### Notes

- Cloudflare DNS management is required and enabled by default
- **The `api` record is DNS-only, and not by choice of a variable.** `proxied`
  is `false` in `cloudflare.tf`, because Cloud Run's domain mapping terminates
  SSL itself and because `FORWARDED_ALLOW_IPS` in `cloudrun.tf` names Cloud
  Run's front end as the one proxy whose `X-Forwarded-For` the API believes.
  Proxied, the right-most entry would be a Cloudflare edge and every visitor
  behind one edge would share a rate-limit bucket. A `dns_proxied` variable
  was documented here and read by no `.tf` file (#376); turning proxying on is
  a change to `cloudflare.tf` and to what the API trusts, not a flag.


## The API's Secrets

The API reads its values from Secret Manager, by reference, as its own
service account (`beats-api`):

| Secret | Env | What it opens |
|---|---|---|
| `beats-db-dsn` | `DB_DSN` | The whole database, read and write |
| `beats-jwt-secret` | `JWT_SECRET` | Every user's session |
| `beats-anthropic-api-key` | `ANTHROPIC_API_KEY` | The coach's spend |
| `beats-github-client-secret` | `GITHUB_CLIENT_SECRET` | The GitHub OAuth app |
| `beats-mail-smtp-url` | `MAIL_SMTP_URL` | Sending mail as the sender's domains. Empty, and read by nothing, until mail is turned on (below) |
| `beats-second-factor-key` | `SECOND_FACTOR_KEY` | The secrets of people's authenticator apps, with the database beside it. Empty, and read by nothing, until they are turned on (below) |
| `beats-oidc-providers` | `OIDC_PROVIDERS` | Each sign-in provider, with the secret of our client there. Empty, and read by nothing, until one is turned on (below) |
| `beats-google-health-client-secret` | `GOOGLE_HEALTH_CLIENT_SECRET` | The OAuth client that reads Google Health. Empty, and read by nothing, until it is turned on (below) |
| `beats-google-health-key` | `GOOGLE_HEALTH_KEY` | People's access to their Google Health, with the database beside it. Empty, and read by nothing, until then |

Terraform (`secrets.tf`) manages the containers, the account and one
`secretAccessor` binding per secret, to that account alone. It never manages
a version, so a value is in no plan, no state and no tfvars, and none is in
the service's spec. A value goes in by hand:

```bash
printf '%s' "$VALUE" | \
  gcloud secrets versions add beats-jwt-secret --data-file=- --project=beats-476914
```

An instance reads `latest` when it starts, so a rotation is a new version
followed by a new revision; a running revision keeps the value it started
with. Re-running the last build does **not** make one: the image is tagged
with the commit, so Terraform sees nothing to change. Force it instead:

```bash
gcloud run services update beats-api --region=europe-west1 \
  --update-labels=rotated=<date> --project=beats-476914
```

Terraform does not manage the template's labels, so the next apply removes
the label again, which costs one more revision and nothing else. Rotating
`beats-jwt-secret` signs everyone out. Disable the old version once the new
revision is serving (`gcloud secrets versions disable`).

`DB_DSN` rotates by **user**, not by password: Atlas holds one password per
user, so changing it in place breaks the running revision until the next one
starts. Create a new database user with the old one's role, add the DSN with
only the user and password swapped, roll the revision, and read its startup
log: startup builds indexes and runs the migrations, so "Application startup
complete" means the new user can write. Then delete the old user. Rolling
back until then is pointing the service at the old version.

Nothing outside Secret Manager holds a value. Before the move (2026-11-15)
they sat in the tfvars secret, the service's spec and the state; the
revisions that carried them were deleted on 2026-11-15, versions 1–8 of
`beats-terraform-tfvars` were destroyed on 2026-12-07, and the state
generations from before the move had already expired under the bucket's
keep-five rule. A plain `DB_DSN` also survived in local state files from
before the GCS backend; those were deleted, and the password they held was
retired the same day (`mongo_user_for_beats` → `beats-api`). No other account
gets a binding on these secrets, and no one a project-level
`secretAccessor`: the operator deployment and its job read secrets of their
own, as Atlas users of their own.

### Mail

Off until `mail_from` is set. In this order, since a revision that names a
secret with no version cannot start, and every deploy after it would fail:

1. Add the first version of `beats-mail-smtp-url`, as above:
   `smtps://api_token:TOKEN@smtp.mx.cloudflare.net:465`, with a Cloudflare token
   that may send mail and do nothing else.
2. Set `mail_from = "pete@mail.lifepete.com"` in the `beats-terraform-tfvars` secret,
   and `mail_reply_to` to an address that somebody reads, since nothing takes mail for
   the first. Run the last build again.

Turning it off is `mail_from` back to empty, which shuts out everybody whose only way in
is a code by email, once those are on (below). Between the two steps, a job says
whether the server takes mail sent from Cloud Run, before anybody relies on it.
It sends one plain mail to each address (`beats/mail_trial.py`), and needs `uv`
and `PYTHONPATH` for the reason `beats-operator-jobs` does (`operator.tf`):

```bash
gcloud run jobs deploy beats-mail-trial --project=beats-476914 --region=europe-west1 \
  --image="$(gcloud run services describe beats-api --project=beats-476914 \
    --region=europe-west1 --format='value(spec.template.spec.containers[0].image)')" \
  --service-account=beats-api@beats-476914.iam.gserviceaccount.com \
  --set-env-vars=PYTHONPATH=src,MAIL_FROM=pete@mail.lifepete.com,MAIL_REPLY_TO=<address> \
  --set-secrets=MAIL_SMTP_URL=beats-mail-smtp-url:latest --max-retries=0 \
  --command=uv --args=run,--no-dev,python,-m,beats.mail_trial,<address>,<address>
gcloud run jobs execute beats-mail-trial --project=beats-476914 --region=europe-west1 --wait
```

Delete the job afterwards: its arguments are the addresses.

### Authenticator apps

Off until `second_factor_enabled` is true, and of use to nobody until people sign
in with something besides a passkey
([docs/account-controls.md](../docs/account-controls.md) § *The authenticator
app*). In this order, for the same reason as mail:

1. Make the key and add it as the first version. Nothing prints it:

   ```bash
   openssl rand -base64 32 | tr -d '\n' | \
     gcloud secrets versions add beats-second-factor-key --data-file=- --project=beats-476914
   ```

2. Set `second_factor_enabled = true` in the `beats-terraform-tfvars` secret, and
   run the last build again.

**It is never turned off, and no version is thrown away, once somebody has an app
on**: their codes answer 409 `SECOND_FACTOR_UNREADABLE`, which leaves them a
recovery code or a passkey. To change the key, the next version is the new one, a
comma, and the old. The API never encrypts again what is there, so the old one
stays for as long as anybody has an app from before. For the same reason no
release from before there was an app may be served again.

### Google Health

Off until `google_health_client_id` is set
([docs/body-data.md](../docs/body-data.md)). In this order:

1. Make a Google Cloud project for this alone. People who end this access at Google end
   every access they gave the project. Enable the Google Health API in it.
2. Set up its consent screen: external users, the two scopes docs/body-data.md
   names, https://lifepete.com and its privacy policy as the links. Publish it: in
   testing, every connection ends after seven days.
3. Make an OAuth client of the kind *Web application* with the redirect address
   `https://lifepete.com/settings?google-health=callback`.
4. Add its secret, and a key that nothing prints. The first command waits for the
   secret, then Enter and Ctrl-D:

   ```bash
   tr -d '\n' | \
     gcloud secrets versions add beats-google-health-client-secret --data-file=- --project=beats-476914
   openssl rand -base64 32 | tr -d '\n' | \
     gcloud secrets versions add beats-google-health-key --data-file=- --project=beats-476914
   ```

5. Change the *Google Health* bullet of PRIVACY.md, which says lifepete.com does not
   offer this yet.
6. Set `google_health_client_id` in the `beats-terraform-tfvars` secret, and run the last
   build again.

To change the key, the next version is the new one, a comma, and the old. Whoever's
access no key opens is asked to connect again.

### Signing in by email

Off until `email_sign_in_enabled` is true
([docs/account-controls.md](../docs/account-controls.md) § *Signing in by email*). What
goes before it, in this order:

1. Mail, tried, and then authenticator apps (both above): whoever can read a mailbox gets
   into the account its address opens, unless an app guards it.
2. PRIVACY.md's words, which are in since 2026-12-17.
3. The web app's release that knows of it, live on lifepete.com.

Then set `email_sign_in_enabled = true` in the `beats-terraform-tfvars` secret, and run the
last build again. `https://api.lifepete.com/api/auth/email` answers `{"offered": true}`.

**Before it goes back to false, count.** It shuts out everybody whose only way in is an
address, and *People* in the back office says how many. For the same reason no release from
before addresses signed anybody in may be served again once somebody has such an account:
to it they are sign-ups that were never finished.

### Sign-in providers

Off until `oidc_redirect_uri` is set. What people are asked and what becomes of their
address is in [docs/account-controls.md](../docs/account-controls.md) § *A first sign-in
through a provider*. **Mail goes first**, or every account made this way gets an invented
address, and so do authenticator apps, or nothing guards these accounts. PRIVACY.md's
words for a provider go in before it, as Google's did on 2026-12-17. Then, for Google:

1. In a Google Cloud project of its own, so that its consent page and review stay apart
   from the back office's, under *Google Auth Platform* and as an owner of the project whom
   Search Console knows as an owner of lifepete.com (read 2026-12-17):
   - *Get started*: the name, **External**, and a support address, which Google shows to
     people and which has to be a Google account's.
   - *Branding*: the home page `https://lifepete.com`, the privacy policy
     `https://lifepete.com/privacy.html`, the authorised domain `lifepete.com`, and the
     logo, square and under 1 MB. One of Google's pages asks for a link to terms as well.
   - *Audience → Publish app*, then *Branding → Verify Branding*, and publish what it
     verified within seven days. Until then people read our domain in place of our name.
     Nothing else is reviewed, since we ask for `openid email profile` alone.
   - *Clients*: a *Web application* that comes back to
     `https://lifepete.com/auth/callback/google`, and another for trying it at home (2).
     A secret is shown once, as its client is made. Google deletes a client that nobody
     used for six months.
2. Try a test client on your own machine, with `http://localhost:8080/auth/callback/google`
   (`api/.env.example`, *OIDC_PROVIDERS*): once with a Gmail account and once with a Google
   account on another address, which is asked for a code.
3. Add `[]` as the first version of `beats-oidc-providers`, as above. Never an empty one:
   the API can't read that, and doesn't start.
4. Set `oidc_redirect_uri = "https://lifepete.com/auth/callback"` in the
   `beats-terraform-tfvars` secret, and run the last build again.
   `https://api.lifepete.com/api/auth/sso/providers` still answers none.
5. Write the real value to a file that only you can read, and check it from `api/`. It
   prints `['google']`, or an error:

   ```bash
   BEATS_ENV_FILE=/dev/null JWT_SECRET=$(openssl rand -hex 32) FORWARDED_ALLOW_IPS=127.0.0.1 \
     OIDC_REDIRECT_URI=https://lifepete.com/auth/callback OIDC_PROVIDERS="$(cat "$FILE")" \
     uv run python -c 'import sys; sys.path.insert(0, "src"); from beats.api.ways_in import get_oidc_registry; print([p.id for p in get_oidc_registry().all()])'
   ```

   Add that same file as the next version, make a new revision by hand at once, as above,
   and delete the file. **A bad value can stop the whole API**, not just the new revision:
   the old one reads the newest version too, each time it starts an instance. If it does,
   add the last good value as a new version. The value is:

   ```json
   [{"id": "google", "name": "Google", "issuer": "https://accounts.google.com",
     "client_id": "…", "client_secret": "…", "allow_signup": true,
     "redirect_uri": "https://lifepete.com/auth/callback/google"}]
   ```

For GitHub, beside it or alone:

1. Register a GitHub App (*Settings → Developer settings → GitHub Apps*), not the one that
   reads commits. Its one callback is `https://lifepete.com/auth/callback/github`. Its one
   permission is *Account permissions → Email addresses: read-only*. No webhook, no
   installation asked for as people authorise it, and *Any account* may use it. Make a
   client secret.
2. Try another on your own machine, with `http://localhost:8080/auth/callback/github`
   (`api/.env.example`): the address is filled in and asks for a code, and the log has no
   `SSO_CLIENT_REFUSED`.
3. Add it to the list in `beats-oidc-providers`, and make a new revision:

   ```json
   {"id": "github", "name": "GitHub", "issuer": "https://github.com/login/oauth",
    "client_id": "…", "client_secret": "…", "allow_signup": true,
    "redirect_uri": "https://lifepete.com/auth/callback/github"}
   ```

   Without a secret or its own callback the API doesn't start, and neither does a new
   instance of the old revision: check the whole list first, as Google's in its step 5.

For Microsoft, which lifepete.com doesn't offer (decided 2026-12-17), so PRIVACY.md would
need its words first:

1. In the Entra admin center, under *App registrations*, register an app for *Any Entra ID
   Tenant + Personal Microsoft accounts*. Its one redirect URI, on the *Web* platform, is
   `https://lifepete.com/auth/callback/microsoft`. It needs no permission but the sign-in
   ones it is made with. **Keep it**: its ids for people are its own, so another app in its
   place would know nobody.
2. Make a client secret. It lasts 24 months at most, and Microsoft advises under 12.
   **Write down the day it ends**: from then on nobody gets in this way. A new one goes into
   `beats-oidc-providers` while the old still works, with a new revision.
3. Try another app on your own machine, with `http://localhost:8080/auth/callback/microsoft`
   (`api/.env.example`): once with a personal account and once with a company's, which is
   said to be one. Some companies let nobody in until their administrator agrees to the app.
4. Add it to the list in `beats-oidc-providers`, and make a new revision:

   ```json
   {"id": "microsoft", "name": "Microsoft",
    "issuer": "https://login.microsoftonline.com/common/v2.0",
    "client_id": "…", "client_secret": "…", "allow_signup": true,
    "redirect_uri": "https://lifepete.com/auth/callback/microsoft"}
   ```

**An `id` is for good**: it is in the address the provider sends people back to. To stop
new accounts and keep the sign-ins, set `allow_signup` to false. Going back is `[]` and a
new revision, and shuts out everybody who has no other way in, so count them first.

## Operator Deployment (One-Time Setup)

**What Cloud Build's account holds.** `cloudbuild-beats-api` was given
`roles/owner`, `resourcemanager.projectIamAdmin` and `serviceUsageAdmin` by
hand (read off the project's IAM policy on 2026-11-08), and `cloudbuild.tf`
grants none of them; that is how CI created the operator's resources, the
monitoring and build viewer roles, and the freeze and status buckets. Decided
2026-11-14: **keep them until every resource in `terraform/` exists in
production, then narrow to what `cloudbuild.tf` grants plus
`roles/iam.securityAdmin` scoped to the project**, which is what a steady
apply still needs to manage the bindings it owns. Narrow by hand, watch the
next apply, and widen back if it fails — a failed apply blocks every API
deploy. The newest resource CI created with them is `operator_api_viewer`
(2026-11-15), the operator's `roles/run.viewer` on the API's service, which
Today's deploy state reads.

The control plane (`beats-operator`, [docs/backoffice.md](../docs/backoffice.md))
is gated behind `operator_enabled = false` until the things below exist, each
made once by hand because no API creates them. Until the flag flips, an apply
creates only the two empty secret containers and the API's deploys stay green.
Production's was turned on this way on 2026-11-08.

### Before the flag

The database below is the one `mongodb_database_name` names: `ptc` in
production, not `beats`.

1. **The database user**, in MongoDB Atlas (custom roles work on every tier,
   M0 and Flex included; a change takes up to 30 seconds to apply):
   - Create a custom role `beatsOperator` on that database: **find on
     every collection**, plus the `collStats`, `dbStats` and
     `listCollections` actions (the capacity page's counts need them), the
     cluster-wide `serverStatus` action (Capacity's connections, added
     2026-11-14; without it the tile says so and the rest of the page
     reads), and
     **insert/update/remove only on**: `users` (suspension,
     `sessions_valid_after`), `credentials` and `second_factors` (a removal that
     waits begins its days anew as a suspension is lifted; both added to this list
     2026-12-16), `account_limits`, `device_registrations`
     (`revoked`), `organisations` (closing), `org_members`, `org_audit`,
     `operator_audit`, `operator_jobs`, `platform_controls` (the switches)
     and `erasure_requests` (the request log) — the last two added
     2026-11-14; add them by hand before the first `control.set` or
     `erasure_request.log`, or the command fails on the write. It creates
     no index. That list is the
     grant — a command that needs another collection changes
     docs/backoffice.md first.
   - Create a database user `beats-operator` with that role. Atlas's access
     list already admits Cloud Run's addresses (the API connects with no VPC
     connector); confirm the new service appears in the access logs after the
     first boot.

2. **IAP's OAuth client.** The project sits in no Google Cloud organisation,
   so Google's managed client is unavailable, IAP answers 502 without a custom
   one, and since Google shut down the IAP OAuth Admin API only the console
   creates it. It goes in before the flag, where every new service inherits it:
   - Under Google Auth Platform, configure the consent screen for **external**
     users; it can stay in *Testing* with the operator as its only test user —
     nobody else is meant to get through it.
   - On the Identity-Aware Proxy page, open the actions of the **All web
     services** row, then *Settings*: choose *Custom OAuth*, *Auto Generate
     Credentials*, *Save*. Nothing else needs the secret, which cannot be read
     back. Leave the toggle on `beats-api` off: that service is public.

3. **The job runner's database user**, also in Atlas: a custom role
   `beatsOperatorJobs` that finds, inserts, updates and removes in **every**
   collection of the database — erasure, an organisation's deletion and the
   purge between them touch nearly all of them — plus `listCollections`, which
   erasure's final sweep calls, and `collStats`, which keeping the database's
   size once a day reads (`database_sizes`, added 2026-11-14; without it the
   run logs a warning and keeps none), creating no index and dropping nothing. A user
   of its own, not the API's or the operator's, so each credential rotates
   alone.

4. **The secrets' first versions** (Terraform manages the containers, which
   stand outside the flag so that these have somewhere to go, and the
   bindings; the values never pass through it):

   ```bash
   printf 'mongodb+srv://beats-operator:...@<cluster>/?appName=beats-operator' | \
     gcloud secrets versions add beats-operator-dsn --data-file=- --project=beats-476914
   printf 'mongodb+srv://beats-operator-jobs:...@<cluster>/?appName=beats-operator-jobs' | \
     gcloud secrets versions add beats-jobs-dsn --data-file=- --project=beats-476914
   ```

5. **IAP's service agent.** The first apply grants it `roles/run.invoker` in
   the same run that enables the API, which may be too soon for the agent to
   exist, and only the beta provider has a resource that creates one. Creating
   it first is harmless if it is already there:

   ```bash
   gcloud services enable iap.googleapis.com --project=beats-476914
   gcloud beta services identity create --service=iap.googleapis.com --project=beats-476914
   ```

### The flag

The flag is set in `terraform.tfvars`, which means a new version of the
`beats-terraform-tfvars` secret, since Cloud Build copies that secret wholesale
on every build:

```hcl
operator_enabled   = true
operator_allowlist = "[{\"sub\": \"accounts.google.com:<id>\", \"email\": \"you@...\", \"role\": \"operator\"}]"
```

`<id>` is the `sub` claim of `gcloud auth print-identity-token` for that account.
`operator_own_accounts = "[\"<account id>\"]"` leaves your own accounts out of the
figures on Results. An account's id is in its Settings, under Security.

Nothing needs merging: re-run the latest `beats-api-build`, because the deploy
lock re-applies a commit that is already live. Watch it. A failed apply blocks
every API deploy, and taking the flag back out of the secret is what unblocks
them.

### After the first apply

Grant the operator's Google account access. **IAP's IAM binding says who
reaches the app; the `operator_allowlist` tfvar says what they may do** — both
name the same people.

```bash
gcloud iap web add-iam-policy-binding --project=beats-476914 \
  --resource-type=cloud-run --service=beats-operator --region=europe-west1 \
  --member=user:you@... --role=roles/iap.httpsResourceAccessor
```

An anonymous request to the service answers 302 to `accounts.google.com`.

### The hostname

`backoffice.lifepete.com` (`operator_domain`) is a Cloud Run domain mapping and
a DNS-only CNAME, both in Terraform. It is also the one origin writes are
accepted from: the `run.app` URL stays up behind the same IAP, and a write from
it answers 403.

Google lets only a verified owner of the domain create a mapping, and every
mapping in this project was created by the owner's account rather than the
deployer's. Production's was made that way on 2026-11-08 and imported. If an
apply ever has to create one and fails on it, do the same:

```bash
gcloud beta run domain-mappings create --project=beats-476914 \
  --region=europe-west1 --service=beats-operator --domain=backoffice.lifepete.com
terraform import 'google_cloud_run_domain_mapping.operator[0]' \
  locations/europe-west1/namespaces/beats-476914/domainmappings/backoffice.lifepete.com
```

Google issues the certificate once the CNAME resolves; this one took about 40
minutes.
