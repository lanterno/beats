# Body data

How long somebody slept and how well, their HRV and their resting heart rate, a
row a day in `biometric_days`. It comes from Google Health, the service that took
Fitbit's place, and is shown on Insights (*Last seven nights*) and in the
companion's Body section. Pete may be given last night's.

lifepete.com does not offer it yet: what turning it on takes is in
[roadmaps/biometric-sync.md](../roadmaps/biometric-sync.md).

## Decisions

1. **Google Health alone.** One connection covers a Fitbit, a Pixel Watch and
   whatever else a person's Google Health app takes in. Oura's API agreement
   forbids giving its data to an AI, whatever the person agrees to, and storing
   more than is strictly needed, so Oura is not built.
2. **Three figures a day, and not what they are made of.** No sleep stages, no
   pulse through the day. Steps have a permission of their own at Google, which is
   not asked for: nothing here is about steps.
3. **Read when somebody looks.** `GET /api/biometrics` and a brief or a chat that
   may use the figures ask for them to be fresh, and one read goes out in half an
   hour at most (`claim`). There is no schedule: the only runner on a tick is the
   operator's, which reads no user content (docs/backoffice.md). A read takes the
   last week again, because a watch away from its phone fills in late, and makes
   the stored days what Google says now: a night deleted there goes here. A figure
   that could not be read stays as it was.
4. **Pete is a question by itself, unticked.** Seeing the figures and having them
   sent to Anthropic are two things to agree to. The answer goes to Google and back
   inside the signed `state`, so the one kept is the one given beside the text it is
   about, and it can be changed in Settings. Kept figures are not told to Pete once
   the connection is gone. They are left out of the prompt that rewrites Pete's memory, which would
   carry them past a no. No outside assistant, API key or organisation reads any.
5. **The dialog comes before Google's page** and says what is read, what for and
   who gets it. Google's policy asks for that apart from any other terms.
6. **A night belongs to the day it ended on**, by the clock where it was slept. It
   is the one Google calls the main sleep, else the longest that is no nap.
7. **Disconnecting asks what becomes of the days.** Neither answer is the default.
   The access is ended at Google as well, and the person is told when Google did
   not confirm that. An access that ran out, or was taken back at Google, is said
   in Settings, and the days stay until the person decides.
8. **Its own Google Cloud project.** Ending one access at Google ends every access
   the person gave that project, so sharing one with Google Calendar would
   disconnect the calendar too.
9. **The tokens are sealed** under `GOOGLE_HEALTH_KEY` (`auth/sealed.py`), bound to
   the account. Without the key that sealed them, people connect again.

## Where it is

`domain/google_health.py` has the reading and the connection,
`infrastructure/google_health.py` the store (`google_health_connections`, one an
account), `api/routers/google_health.py` the routes. Google's answers are read as its
reference describes them; a line that starts `GOOGLE_HEALTH_UNREADABLE` in the log
is a read that failed, with the kind and the status and never a figure.

## Running it on your own server

1. In a Google Cloud project used for nothing else, enable the Google Health API.
2. Set up its consent screen for external users with the two scopes
   `googlehealth.sleep.readonly` and
   `googlehealth.health_metrics_and_measurements.readonly`, and publish it. Left in
   testing, every connection ends after a week. Unverified, it shows a warning and
   takes 100 people at most.
3. Make an OAuth client of the kind *Web application* whose redirect address is your
   server's `/settings?google-health=callback`.
4. Set `GOOGLE_HEALTH_CLIENT_ID`, `GOOGLE_HEALTH_CLIENT_SECRET`,
   `GOOGLE_HEALTH_REDIRECT_URI` and `GOOGLE_HEALTH_KEY`
   (`openssl rand -base64 32`).
