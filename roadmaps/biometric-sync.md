# Body data has no source

**Blocks:** the coach's "last night's biometrics" lines, the companion's Body
section and the body card on its Today: all three read `biometric_days`, and
nothing writes it. **Blocked by:** a decision (below).

Fitbit and Oura used to be offered in Settings. Connecting stored a token and
nothing ever fetched with it (found on 2026-12-07, #422), and by December 2026
both services had closed the way in that LifePete used, so the offer was taken
out on 2026-12-25. What is left answers for whoever connected before: Settings
shows them the service with a button that removes the token, `/status` and
`/disconnect` serve that, and the addresses that began a connection answer 410
(`FITBIT_CLOSED`, `OURA_TOKENS_ENDED`) to the apps already installed.

## What the two services offer now

Read on 2026-12-25.

- **Fitbit.** The old Web API and its OAuth endpoints were switched off on
  2026-10-30; its token endpoint says so itself and points to the Google Health
  API. That one is open to third parties through Google Cloud and has sleep,
  HRV, resting heart rate and steps. Old tokens do not carry over: everybody
  consents again. An app that Google has not verified is capped at 100 people,
  and going past that takes verification and a security review by a third party.
- **Oura.** Its docs mark personal access tokens as deprecated, since December
  2025; whether one made earlier still works was not tried. The way in is an
  OAuth app, with refresh tokens that work once. Somebody with a third-generation
  ring or newer needs a paid membership for the API to answer. Its terms on
  giving the data to an AI were not read, and the coach would do exactly that.

## Decision

Build it again on one or both of those, or give body data up. Giving it up means
taking out the companion's Body section and its sample days, the card on Today,
`/api/biometrics`, the coach's lines and the paragraphs in PRIVACY.md. Either way,
whether to delete the tokens still stored, which open nothing, is a question for
the operator.

## Work, if it is built again

- Decide when a sync runs: on the brief's request for yesterday, or on a
  schedule. The API has no scheduler of its own; the operator's job runner
  (`beats-operator-jobs`) is the only thing that runs on a tick, and it
  reads no user content by design (docs/backoffice.md), so a scheduled sync
  would need a home of its own.
- Write `biometric_days` in the shape `api/src/beats/coach/context.py` reads:
  `sleep_minutes`, `sleep_efficiency`, `hrv_ms`, `resting_hr_bpm`,
  `readiness_score`.
- **Before the release that starts it**, change PRIVACY.md's integrations
  bullet and the coach's biometrics bullet to say exactly what is fetched,
  and add the fields to DATA.md.
- Put body data back into the Play listing
  (`companion/store/android/en-US/full_description.txt`) only then.
