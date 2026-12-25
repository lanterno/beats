# The hourly summaries nobody sends

**Blocks:** nothing. **Blocked by:** no companion in use may still read them: the one that counts for itself is
1.1.0, released on 2026-12-25 to Google Play's closed test.

`/api/signals/summaries` takes and gives hourly summaries of what was in front: how many readings of each
kind of app an hour held. They are kept in `signal_summaries`. No daemon in this repository sends one, and
nothing here reads them any more: the companion's *Where your attention went* is counted from
`dominant_category`, which every reading the daemon sends carries.

## What must not happen

- The daemon does not start sending the summaries. They would say a second time what the readings say, and
  PRIVACY.md would have to name them.
- The endpoints do not go before the companions that call them. The Flow screen takes a failure for an empty
  answer, so an old companion would lose nothing it has, but the API's log would fill with 404s.
- `DELETE /api/signals/all` keeps deleting the collection for as long as it exists: an account may hold rows
  from before.

## Work

- [ ] **The summaries go** (S, once the testers' phones have 1.1.0). Both routes, `SignalSummary`, its
  repository and index, its place in the operator's list of collections, its count in the answer of
  `DELETE /api/signals/all` (`deleted_summaries`), and its line in [DATA.md](../DATA.md). A startup pass drops
  the collection, or its rows would outlive the code that deletes them.
