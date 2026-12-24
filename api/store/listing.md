# The MCP server's listings

What Anthropic's connector directory and the MCP Registry are told. How to submit is in
[roadmaps/mcp.md](../../roadmaps/mcp.md#listings). A change to what an assistant can read or
do changes the answers here, [PRIVACY.md](../../PRIVACY.md) (*Outside assistants*) and
[the help page](../../site/docs/connect-an-assistant.md) in one commit.

The limits are the directory's, read on 2026-12-24
([its guide](https://claude.com/docs/connectors/building/submission.md)). Nothing here may
suggest that Anthropic recommends LifePete or works with it.

## Connector directory

| It asks for | Answer |
|-------------|--------|
| Name | LifePete |
| Permanent short name | `lifepete` |
| Server URL | `https://api.lifepete.com/api/mcp` |
| Documentation | `https://lifepete.com/docs/connect-an-assistant.html` |
| Privacy policy | `https://lifepete.com/privacy.html` |
| Support | `contact_email` in `shared/brand.json` |
| Icon | `https://lifepete.com/pwa-512.svg`, or `apple-touch-icon.png` there (180 px) |
| Categories | The first that fits of: productivity, time tracking, human resources |
| Signing in | OAuth. Claude's own published identity (CIMD), so no client id or secret |
| Reads or writes | Both |
| Whose service | Our own |
| Health data | None is looked up. One case: a person can ask to have a sick day marked. The assistant then sends the dates and "sick", and LifePete's answers to that same request repeat it, for three days at most. Every other answer says "day off" and never the reason. Biometrics can't be reached |
| Needed first | A LifePete account, free at lifepete.com |

### One line

200 characters at most.

> Ask about your working hours, overtime balance, vacation and what clients owe you, and start or stop your timer, with the figures from your own LifePete account.

### Description

2,000 characters at most.

> LifePete is a time tracker for your own hours. Connect it, and Claude can answer from your real figures instead of guessing.
>
> What you can ask about:
> • This week: hours against each project's goal, or against your work contract after public holidays and days off
> • Your overtime balance today, and where it would stand by Sunday
> • Vacation taken, planned and left
> • Past weeks, a single day's sessions and their notes
> • Freelance work: what each client owes for a month, and how much of a budget is left
>
> What it can do, if you allow it when you connect:
> • Start, switch and stop your timer
> • Leave a note on a project for the next time you work on it
> • Ask to add a session you forgot, mark a day off or set a week's plan. Nothing is written until you approve it in LifePete
>
> You decide which projects Claude sees, what it may do and for how long. Everything but reading is off until you switch it on, nothing can be deleted, and you can disconnect it at any time in LifePete's settings.
>
> You need a LifePete account, which is free for one person. If you belong to an organisation in LifePete, Claude sees your own hours and requests, never a colleague's.
>
> LifePete is in beta and open source.

### Examples

It asks for three at least.

1. **"Go over my week with me."** Hours against each goal, what is left, and for a day job the balance and Sunday's outlook.
2. **"Am I ahead or behind on my contract, and how many vacation days do I have left?"** The overtime balance and the year's vacation.
3. **"What does each client owe me for November?"** Lines, hours and totals for each currency.
4. **"Start my timer on Harbour."** Needs *Start and stop my timer*.
5. **"I forgot to track yesterday from 9 to half past 11 on Harbour."** Needs *Ask to change my hours*. Claude gives a link, and the session is written once it is approved there.

### For a reviewer

> LifePete has no passwords. Please sign up at https://lifepete.com with a passkey or a code sent to your email, which takes a minute, then create a project and run its timer. In Claude, add the connector and choose what it may do on the page that opens. To try every tool, switch on all three permissions. Make one project a "Day job" and fill in its work contract, with the vacation days per year, which are optional there. Make another "Freelance", with a client that has an hourly rate, and run its timer for a few minutes. The tools for contracts, vacation and billing answer about those.

## MCP Registry

The entry is [server.json](../../server.json): the same name and address, and its own line of 100 characters at most:

> Your tracked hours, goals, contract balance and timer, for the assistant you already use.
