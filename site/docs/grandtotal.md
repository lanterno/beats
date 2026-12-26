# Hours into GrandTotal

[GrandTotal](https://www.mediaatelier.com/en/GrandTotal/) writes invoices on the Mac. With this plug-in it takes the billable sessions of your freelance projects from LifePete, each with its client, project, note and price.

**[Download the plug-in](LifePete.grandtotalplugin.zip)**

## Set it up

1. In LifePete, give your freelance project a client and a rate, on its page under Billing. Only sessions of such projects can be invoiced.
2. In LifePete, open Settings → Integrations → API keys and make a key. Copy it: it is shown once.
3. Unzip the download and double-click `LifePete.grandtotalplugin`. GrandTotal installs it.
4. In GrandTotal's settings, open the plug-in and paste the key.
5. Choose File → Import Time Entries in GrandTotal.

If you run your own LifePete, put its address in the plug-in's Server field.

## What it brings

- **Billable sessions, from the last year.** Turn on "Load sessions older than a year" for all of them. A session you marked as not billable is left out.
- **The rate you set in LifePete** on the day of the session. A session without a rate gets GrandTotal's default rate.
- **The session's own note.** Notes that AI assistants left are not brought along.
- A timer that is still running is left out until you stop it.

An amount is the session's exact time at its rate. LifePete rounds each line of a month's report once, so its total can differ from the invoice's by a few hundredths.

## What it can do to your data

The plug-in only reads. It asks LifePete for your billable sessions with your key, and sends nothing else and to nobody else. GrandTotal keeps the entries you import on your Mac. To cut it off, revoke the key in LifePete's Settings.

The key works for as long as you chose when you made it. When it ends, the plug-in says so: make a new one and paste it in.

## When something is wrong

| The plug-in says | What to do |
|------------------|------------|
| LifePete refused the API key | The key ended or was revoked. Make a new one |
| There are no billable sessions | Give the project a client under Billing, and check that the session is marked billable |
| The server in this plugin's settings did not answer as LifePete does | Check the Server field. If you run your own LifePete, update it |

When a list can't be loaded to its end, the plug-in gives GrandTotal none of it, so that no invoice is short without your knowing.
