# Pete: the MCP server's next steps

Pete is built ([docs/pete.md](../docs/pete.md)), and so is the MCP server's
first cut, shipped 2026-12-15 ([docs/mcp.md](../docs/mcp.md)): reads only,
over a token the person pastes into their assistant. The owner decided on
2026-12-13 to leave two things for later, and they are this file: **OAuth**
and **writes**. Neither is started, and nothing blocks either but deciding to
build it.

## What not to redo

- Pete still calls his tools in process, never through the server (decision 1
  in docs/mcp.md). Neither step below changes that.
- A tool is added once, to the registry (`coach/tools.py`), with the doors
  that offer it. A write offered to Pete is not thereby offered to outside
  assistants: give it the `pete` door only until its MCP scope exists.
- The token stays the only key to `/api/mcp`. OAuth adds a second way to
  obtain one, not a second kind of credential at the route.

## OAuth 2.1

**What the build found, 2026-12-15:** the roadmap assumed claude.ai and
Claude Desktop take only OAuth. They take a pasted API key too, sent as
`Authorization: Bearer`, which is how they connect today. OAuth is therefore
not what lets claude.ai in. It is still worth building for two reasons:

- **An organisation's connector.** A Team or Enterprise owner who adds a
  connector with an API key gives every member that one key, which here means
  one person's hours (docs/mcp.md tells people to add it for themselves only).
  With OAuth each member signs in as themselves, and LifePete can be offered
  to a whole organisation.
- **No token to copy.** The person signs in to LifePete in a browser and
  approves the assistant, and the token is minted by that flow, held by the
  client and refreshed. Nothing pasted, so nothing to leak from a config file.

Shape: LifePete as its own authorization server (authorization code with
PKCE, which `/api/auth/sso` already does as a client), a consent page in the
SPA that names the assistant and what it will read, and the protected-resource
metadata the protocol asks for on a 401. Claude offers its own client
(CIMD), dynamic registration (DCR) or a client the server issues. Supporting
CIMD alone may be enough, and is the least to run. Check the clients'
documentation again before choosing. Tokens minted this way should appear in
the same Settings list as pasted ones, and be revoked the same way.

## Writes

Starting and stopping the timer, logging a session, editing a note. MCP lets
a client ask the person before a call runs, but whether it asks is the
client's choice, so a write is safe to expose only once the server itself can
refuse what the person did not mean. Needs:

- **a scope on the token**, chosen when it is made (reads, or reads and
  writes), checked by the server and shown in the Settings list;
- **each write tool marked** (`readOnlyHint: false`, and `destructiveHint` on
  anything that removes), with every refusal the HTTP route gives (the
  approved-month lock, an organisation's fields, a running timer) kept;
- **the no-free-text rule** (the app takes no free-text input on create, as
  `api/src/beats/api/schemas.py` says beside the beat models): an assistant
  writing a note is still free text, which is a decision to make before a
  note-writing tool exists.

## Work

1. OAuth 2.1, as above: authorization server, consent page,
   protected-resource metadata, the Settings list showing what OAuth minted.
2. A write scope on the token, then the timer's start and stop as the first
   writes, behind it.
