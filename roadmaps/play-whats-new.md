# Play's "What's new" misses commits pushed straight to main

Blocks nothing; found 2026-12-09 releasing `companion-v1.0.2-rc.1`.

The *What's new* step in `.github/workflows/release-android.yml` builds the
text Play shows from `git log --first-parent --merges` since the previous
`companion-v` tag, one line per merged PR. Since this repo moved to pushing
straight to main, app changes land as plain commits, not merges, and the step
never sees them. The 1.0.2-rc.1 notes listed six PR titles from October and
nothing after, so the coach's rename to Pete, the biggest change in the build,
was missing.

The fix is to read the commits themselves: `--no-merges` subjects since the
previous tag on the same paths, minus `test`, `docs`, `chore` and `ci`
subjects, with the conventional prefix dropped as `companion/android/play_notes.py`
already does for PR titles. A commit subject then has to read well on a phone,
as a PR title did (companion/store/README.md, *Releasing a build*, says so of
PR titles and would change with it).
