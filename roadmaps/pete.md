# Pete: the MCP server

Pete, the assistant and mascot, is built: his name, voice, drawings and
nudges are in [docs/pete.md](../docs/pete.md). What the owner decided on
2026-12-08 and left for after the rest is **an MCP server for LifePete that
Pete talks to**. Nothing blocks it; it waits on a design the owner reviews
before anything is built.

## Work

1. **The design**, for the owner to review: what the server exposes (reads
   only, or writes such as starting a timer behind a confirmation), whether
   Pete reaches the API through it or it is also for other assistants
   (Claude Desktop, an editor's), how it authenticates (a session, a device
   token, or a token of its own, and what a token may reach), and where it
   runs (inside the API, or beside it).
