# Fitbit and Oura connect but never sync

**Blocks:** the coach's "last night's biometrics" lines, which read
`biometric_days` and find nothing there. **Blocked by:** nothing in the code;
testing it for real needs a Fitbit or an Oura account.

Found on 2026-12-07, checking PRIVACY.md against the code (#422).

## What is wrong

Connecting Fitbit (OAuth) or Oura (a personal access token) stores the token,
and for Oura the user's id, and does nothing else. Each service has a
`fetch_daily` (`api/src/beats/domain/fitbit.py`, `api/src/beats/domain/oura.py`)
that nothing calls: no route, no startup task, no job. `biometric_days`, the
one collection the coach reads (`api/src/beats/coach/context.py`, the
"Last night's biometrics" block), is written only by `POST
/api/biometrics/daily`, and no client calls that either: the companion's
`postBiometricDay` (`companion/lib/services/api_client.dart`) has no caller.

So a person who connects either sees the integration as connected, and the
coach never hears of their sleep. PRIVACY.md now says so ("connecting stores
the token and nothing more") rather than promise a read that does not
happen.

## Work

- Decide when a sync runs: on the brief's request for yesterday, or on a
  schedule. The API has no scheduler of its own; the operator's job runner
  (`beats-operator-jobs`) is the only thing that runs on a tick, and it
  reads no user content by design (docs/backoffice.md), so a scheduled sync
  would need a home of its own.
- Call `fetch_daily` and write `biometric_days` in the shape `context.py`
  reads: `sleep_minutes`, `sleep_efficiency`, `hrv_ms`, `resting_hr_bpm`,
  `readiness_score`. The two services do not read the same things: Fitbit's
  would give sleep, resting heart rate and steps (no HRV); Oura's sleep,
  readiness, HRV and resting heart rate.
- **Before the release that starts it**, change PRIVACY.md's integrations
  bullet and the coach's biometrics bullet to say exactly what is fetched,
  and add the fields to DATA.md.
