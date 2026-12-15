# Saying when a way into the account was added

Found on 2026-12-15, while building the notice of a new assistant
([docs/mcp.md](../docs/mcp.md), decisions 105 to 108).

Somebody holding a session taken within ten minutes of its sign-in can connect
an assistant, add a passkey of their own, or link a sign-in of their own
([docs/account-controls.md](../docs/account-controls.md), *Fresh sign-in*). The
web app says when the first was done. It says nothing of the other two, which
are worse: signing out everywhere ends an assistant, and neither of them. The
assistant's notice asks the person to look for them, but is shown only when an
assistant was connected as well.

## Work

1. **The same notice for a new passkey and a linked sign-in**, remembered in the
   browser by id like an assistant (`told.ts` in
   `ui/client/features/assistant-access`), and never on the server. One the
   person added in this browser is no news there. Settings → Security lists both
   already, so it may need no change to the API; check that each row has an id
   and the time it was added. One notice should say all three, not a panel each.
