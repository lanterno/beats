# Connect an assistant

Use the AI assistant you already have to ask about your hours: "How is my week going?", "How much overtime do I have?", "What does Studio Kite owe me for November?" If you let it, it can also run your timer.

You need a LifePete account. Nothing is shared until you connect an assistant and say yes.

## Claude

On the web and in the desktop app:

1. Open [Connectors in Claude](https://claude.ai/customize/connectors), press *Add*, then *Add custom connector*.
2. Paste this address and press *Continue*. If Claude asks for a name, write `LifePete`.

   ```
   https://api.lifepete.com/api/mcp
   ```

3. Leave what Claude marks as *Detected* as it is, and press *Add*.
4. Press *Connect*. LifePete opens in your browser. Choose what Claude may see and do, and press *Connect* there too.

[This link](https://claude.ai/customize/connectors?modal=add-custom-connector&connectorName=LifePete&connectorUrl=https%3A%2F%2Fapi.lifepete.com%2Fapi%2Fmcp) is a shortcut that fills in the name and the address. If it doesn't open the window, go by the steps. On Claude's Free plan you can have one custom connector.

Then ask: "How is my week going?"

If your company or school runs your Claude, one of its owners adds the connector once for everybody. Each person then presses *Connect* and signs in to their own LifePete, so nobody sees anybody else's hours.

## Claude Code

```sh
claude mcp add --transport http lifepete https://api.lifepete.com/api/mcp
```

Then type `/mcp`, choose `lifepete` and sign in. Add `--scope user` to have it in all your projects and not only in this one.

The ready-made questions are commands here: `/lifepete:weekly_review`, `/lifepete:stand_up`, `/lifepete:contract_check`, `/lifepete:month_end` and `/lifepete:start_work`.

If you use [the desktop daemon](https://github.com/lanterno/beats/blob/main/daemon/README.md), you can also add it to Claude Code directly:

```sh
claude mcp add --scope user beatsd -- beatsd mcp
```

It tells Claude whether you are concentrating right now, straight from your computer, and which project the folder you work in belongs to. It can read nothing else, and works beside the connection above or without it.

## Other assistants that can sign in

The address is the same everywhere: `https://api.lifepete.com/api/mcp`. Where you can pick how to sign in, pick OAuth with a client ID metadata document, also called CIMD.

- **ChatGPT**, on the web: *Plugins → + → Add custom MCP server*. Not every plan has this, and in a company an admin may have to do it.
- **VS Code**: run *MCP: Add Server* from the Command Palette, choose HTTP and give the address.
- **Codex**: put the address into `~/.codex/config.toml`, then run `codex mcp login lifepete`.

```toml
[mcp_servers.lifepete]
url = "https://api.lifepete.com/api/mcp"
```

## With a token

Some assistants can't sign in this way yet, among them Cursor and Gemini CLI. Give those a token:

1. In LifePete, open *Settings → Integrations → Assistants* and press *Use a token, for an assistant that can't sign in*. Give it a name, choose what it may see and do, and press *New token*.
2. Copy the token. It is shown only once. The address shown with it already carries your time zone.
3. Give both to the assistant.

Cursor reads them from `~/.cursor/mcp.json`, with the token in an environment variable:

```json
{
  "mcpServers": {
    "lifepete": {
      "url": "https://api.lifepete.com/api/mcp?tz=Europe/Zurich",
      "headers": { "Authorization": "Bearer ${env:LIFEPETE_TOKEN}" }
    }
  }
}
```

Gemini CLI takes them in one command:

```sh
gemini mcp add --transport http --header "Authorization: Bearer $LIFEPETE_TOKEN" \
  lifepete "https://api.lifepete.com/api/mcp?tz=Europe/Zurich"
```

A token is like a key: whoever has it can read your hours. Never put it in a file that you share, and never use one for a whole team, since everybody would then read your hours.

## What you choose

- **Which projects.** Every one, or only some. With only some, it can't see your score, patterns, nudges or focus, which take in all your work.
- **What it may do.** Reading is always included. The rest is off until you switch it on:
  - *Start and stop my timer.*
  - *Leave notes* on your projects, for you and for the assistant that works there next.
  - *Ask to change my hours*: add a session you forgot, mark a day off, or set the plan for a week. **Nothing is written until you approve it in LifePete**, each time.
- **For how long.** 30 days, 90 days or a year. After that you connect it again.

An assistant can't delete anything.

## Pictures in the conversation

Ask about your week, today or one project's past weeks, and Claude can draw the answer: a bar for each project against its goal, your day as a ring, or a column for each week with your balance below. That works on the web, in the desktop app and on your phone, and in other assistants that can show such views. Others answer in words, with the same figures.

## Things to ask

- "Go over my week with me."
- "Am I ahead or behind on my contract, and what if I stop now?"
- "How many days of vacation do I have left?"
- "Before you interrupt me with a question, check whether I'm concentrating." This needs [the desktop daemon](https://github.com/lanterno/beats/blob/main/daemon/README.md), which measures it on your computer.
- "Write my stand-up from yesterday's and today's sessions."
- "What does each client owe me for last month?"
- "Start the timer on Harbour." This needs *Start and stop my timer*.
- "I forgot to track yesterday from 9 to half past 11 on Harbour." This needs *Ask to change my hours*. You get a link to approve it, which works for 24 hours.

## What happens to your data

What an assistant reads goes to the company that runs it, for Claude that is Anthropic, and is handled under your account and their terms there. LifePete sends it nothing by itself, only answers to what it asks. [The privacy policy](https://lifepete.com/privacy.html#outside-assistants-mcp) lists everything it can and can't read.

To disconnect one, open *Settings → Integrations → Assistants* in LifePete and revoke it. It stops at its next question. The same place lists what each assistant changed.

## If something doesn't work

- **LifePete asks you to confirm that it's you.** Letting an assistant in takes a sign-in from the last ten minutes. Confirm, and it goes on where you were.
- **It can't start your timer or leave a note.** You didn't switch that on when you connected it. That can't be changed afterwards: revoke it and connect it again.
- **It mixes up yesterday and today.** With a token, the address needs your time zone at its end, as in `?tz=Europe/Zurich`. An assistant that signed in keeps the time zone you had then: if you have moved, revoke it and connect it again.
- **It has stopped working.** Its time is over, nobody used it for 90 days, or you signed out everywhere without ticking *Keep my assistants and API keys*. Connect it again.
- **You can't connect another one.** Ten is the most. Revoke one you no longer use.
- **Anything else:** [write to me](mailto:[[contact]]) or [open an issue](https://github.com/lanterno/beats/issues).

Whoever builds assistants finds the details in [the reference of the MCP server](mcp.html).
