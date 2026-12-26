# Hours into GrandTotal

[GrandTotal](https://www.mediaatelier.com/en/GrandTotal/) writes invoices on the Mac. With this plug-in it takes the billable sessions of your freelance projects from LifePete, each with its client, project, note and price.

**[Download the plug-in](LifePete.grandtotalplugin.zip)**

## Set it up

1. In LifePete, give your freelance project a client and a rate, on its page under Billing. Only sessions of such projects can be invoiced. The rate counts from the day in its "From" field, so choose the day of the first session you want to bill, or an earlier one.
2. In LifePete, open Settings → Integrations → API keys and make a key. Copy it: it is shown once.
3. Unzip the download and double-click `LifePete.grandtotalplugin`. GrandTotal installs it.
4. In GrandTotal's settings, open the plug-in and paste the key.
5. Choose File → Import Time Entries in GrandTotal.

If you run your own LifePete, put its address in the plug-in's Server field.

## What it brings

- **Billable sessions, from the last year.** Turn on "Load sessions older than a year" for all of them. A session you marked as not billable is left out.
- **The rate you set in LifePete** on the day of the session. A session from before the first rate gets GrandTotal's default rate.
- **The session's own note.** Notes that AI assistants left are not brought along.
- A timer that is still running is left out until you stop it.

An amount is the session's exact time at its rate. LifePete rounds the hours of each line in a month's report to a hundredth before it prices them, so the two can differ by up to half a hundredth of an hour for each line: 0.75 at a rate of 150.

## What it can do to your data

The plug-in only reads. It asks LifePete with your key for the sessions of the projects you bill, their notes included, and gives GrandTotal only the billable ones. It sends nothing else, and nothing to anybody else. GrandTotal keeps the entries you import on your Mac. To cut it off, revoke the key in LifePete's Settings.

The key works for as long as you chose when you made it, and stops sooner if it isn't used for 90 days. When it ends, the plug-in says so: make a new one and paste it in.

## When something is wrong

| The plug-in says | What to do |
|------------------|------------|
| LifePete refused the API key | The key ended, was revoked or wasn't used for 90 days. Make a new one |
| There are no billable sessions | Give the project a client under Billing, and check that the session is marked billable |
| Nothing, but a session has GrandTotal's rate or none | The rate in LifePete starts after that session. Under Billing, set its "From" day earlier |
| The server in this plugin's settings did not answer as LifePete does | Check the Server field. If you run your own LifePete, update it |

When a list can't be loaded to its end, the plug-in gives GrandTotal none of it, so that no invoice is short without your knowing.
