# The companion's smoke test sees one screen

**Blocks:** nothing. **Blocked by:** nothing.

The *Android smoke test* of `.github/workflows/companion.yml` is to open every place on sample
data and keep a picture of each. Every picture is of the pairing screen, in each run looked at
from 2026-12-27 to 2026-12-30, and the job is green: it fails on a crash and on nothing else. So a
release still proves that the app starts, and no longer that a screen draws on a phone.

`companion/android/smoke-test.sh` starts the app with `--es route /sample/today`, which
`_launchSample` in `companion/lib/main.dart` reads as the launch route. Somewhere between the two
the route is lost; where is not looked into yet.

## Work

- [ ] Find where the launch route is lost, and open the places again.
- [ ] Fail the job when a place shows the pairing screen, so that this can't go unseen again.
