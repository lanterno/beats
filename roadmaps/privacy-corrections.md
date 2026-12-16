# Two sentences of PRIVACY.md that the code doesn't keep

Found on 2026-12-16, checking the words on mail and the authenticator app. Both are older
than those, and each is the owner's to settle: change the promise, or the code.

## Work

- **Logs** says that the API's own log lines name an account's id on a list of rare
  events, *"and never in ordinary use"*. They also name it when a coach brief, chat or
  memory rewrite fails or meets a limit, when a write limit refuses, when an app sends the
  same change twice (`api/middleware/idempotency.py`, whose key holds the id: ordinary for
  an app that was offline) and when an account is erased. Either the list grows and *never
  in ordinary use* goes, or the idempotency line stops naming it.
- **Export and deletion** calls an organisation's working-time record the one exception. An
  invitation sent to the person's address that they never accepted stays too
  (`org_invites`), and so does the address in the audit log's `member.invited`, also in an
  organisation they never joined. Either the page says so, or erasure clears both.
