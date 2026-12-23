# Pete's section in the companion, kept current

**Blocks:** nothing. **Blocked by:** nothing; it reaches people with the next release of the companion.

The companion reads Pete's brief, the conversation and what he remembers once, when his section is opened
(`_CoachScreenState.initState`, `companion/lib/screens/coach_screen.dart:52`). On the Mac the app lives on
behind its menu bar icon when the window is closed, so the section can stand open for days. What was changed on
the web meanwhile is not on it: a conversation carried on there, or a memory rewritten or cleared, which is
where the section itself sends people. Opening another section and coming back reads everything again.

## What must not happen

- **Coming back without a network takes nothing away.** `_loadBrief` takes any failure for no brief, and
  `getTodayBrief` answers null to every status but 200 (`companion/lib/services/api_client.dart:386`). The
  section would then offer to write a brief that is there already, from the month's budget.
- **A question sent right after coming back stays.** The conversation is replaced only if no reply is being
  written by the time its answer is in: `_streaming` is looked at after the wait, not before it.
- The chat does not jump to its end each time the app comes to the front, and what is typed in the box stays.

## Work

- [ ] **1. Read again when the app comes to the front** (S). An `AppLifecycleListener` whose `onResume` reads
  the three again within the rules above, and the dialog with the memory, if it is open, shows the new one.
  *Done when* a widget test brings the app back over changed answers, an empty conversation among them, and
  finds only the new ones, and over a network that fails finds the old ones.
- [ ] **2. The date beside *Pete's morning brief*** (S). At text sizes from 130 % it runs off a phone 360 px
  wide on some days (`coach_screen.dart`, the row under the brief's `Panel`). In place of the `Spacer` and the
  date's `Text`: `Expanded(child: Text(…, textAlign: TextAlign.end, overflow: TextOverflow.ellipsis))`, which
  was tried and cuts nothing at 100 %. `Flexible` beside the `Spacer` cuts it at every size.
