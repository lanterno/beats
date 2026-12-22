# The hourly summaries nobody sends

**Blocks:** nothing. **Blocked by:** nothing for step 1; step 2 waits until no companion in use reads them.

`/api/signals/summaries` takes and gives hourly summaries of what was in front: how many readings of each
kind of app an hour held. They are kept in `signal_summaries`. No daemon in this repository sends one, and
the companion only reads them. So *Where your attention went* on its Flow screen, which is drawn from them
(`companion/lib/screens/flow_screen.dart:95`), never shows for anybody: only the companion's sample data has
any (`companion/lib/services/sample_api.dart:287`).

The same is in every reading the daemon does send: `dominant_category`, once a minute. The Flow screen has
loaded those readings already, for the chart above.

## What must not happen

- The daemon does not start sending the summaries. They would say a second time what the readings say, and
  PRIVACY.md would have to name them.
- The endpoints do not go before the companions that call them. The Flow screen takes a failure for an empty
  answer, so an old companion would lose nothing it has, but the API's log would fill with 404s.
- `DELETE /api/signals/all` keeps deleting the collection for as long as it exists: an account may hold rows
  from before.

## Work

- [ ] **1. The companion counts the readings** (S). `flow_screen.dart` adds up `dominant_category` over the
  day's readings, and `getSignalSummaries` goes, with its sample. *Done when* *Where your attention went*
  shows in a widget test that has readings and no summary.
- [ ] **2. The summaries go** (S, a release of the companion later). Both routes, `SignalSummary`, its
  repository and index, its place in the operator's list of collections, its count in the answer of
  `DELETE /api/signals/all` (`deleted_summaries`), and its line in [DATA.md](../DATA.md). A startup pass drops
  the collection, or its rows would outlive the code that deletes them.
