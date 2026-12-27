# The REST API

Read your own hours from a script, a spreadsheet or a display on the wall. The API answers in JSON with the figures the app shows. It only reads: nothing in LifePete can be changed through it. To let an AI assistant read them, [connect it instead](connect-an-assistant.html).

## Start here

1. In LifePete, open Settings → Integrations → API keys.
2. Say what the key is for, whether it reads every project or only some, and how long it works.
3. Copy the key. It is shown once.

Send it with each request:

```sh
curl "https://api.lifepete.com/api/v1/week" \
  -H "Authorization: Bearer $LIFEPETE_KEY"
```

```json
{
  "timezone": "Europe/Zurich",
  "today": "2026-12-24",
  "covers": "every_project",
  "week_of": "2026-12-21",
  "projects": [
    {
      "project_id": "6b2b8f0e4c1d2a3b4c5d6e7f",
      "project_name": "Harbour",
      "worked_hours": 19.5,
      "counted_from_other_projects_hours": 0.0,
      "goal_hours": 25.6,
      "goal_type": "target",
      "goal_set_by": "contract",
      "left_hours": 6.1,
      "goal_met": false,
      "balance_hours": 4.25,
      "contract_withheld": false
    }
  ],
  "unreadable": []
}
```

If you run your own LifePete, the paths are the same on your own address.

## Your key

- **Whoever has the key can read what you gave it.** Keep it out of web pages, shared sheets and code that others see. If one gets out, revoke it in Settings, and the next request with it is refused.
- A key works for 30 days, 90 days or a year, as you choose. One that nothing uses for 90 days stops by itself.
- Signing out everywhere revokes your keys too, unless you keep them.
- An account has at most ten keys. Give each script its own, so that you can revoke one and leave the rest.
- A key opens the addresses below and nothing else. It can't be used from a web page on another site: browsers refuse that.

A key for some projects reads those alone. Every total is of those, and a timer on another project reads as no timer.

## A contract that counts several projects

An employer's contract can count the hours on all of the organisation's projects towards its weekly hours. The project it is on then has `contract_counts_other_projects`.

- `worked_hours` in a week stays the project's own. Add those up for a total over projects.
- `counted_from_other_projects_hours` beside it is what the contract counts from the others. `left_hours` and the balance have both taken into account. In `/week`, those hours are in that project's own row too, if it is still on the list.
- The timesheet is the contract's, so its `worked` is everything the contract counts, and `difference` and `balance` follow from that. **The project's own hours are `worked` less `worked_elsewhere`.**
- `balance_today` is the contract's too: there the project's own are `worked_hours` less `counted_from_other_projects_hours`.
- Without such a contract the figure for other projects is 0, and there is nothing to take off.
- **A key that wasn't given every project with such hours isn't told the contract's figures**, since your hours on the others could be worked out from them. `contract_withheld` is then `true`, the week's goal and the balance are `null`, `adjustments` is empty and the timesheet is refused. The project's own hours, its vacation and its days off are there as always.

## What every answer has

| Field | What it is |
|-------|------------|
| `timezone` | The time zone that days, weeks and times are in |
| `today` | Today's date there |
| `covers` | `"every_project"`, or `"given_projects"` for a key that reads only some |

Your time zone decides where a day begins. A key has the one your browser was in when you made it. Add `tz` to any address to use another, such as `?tz=Asia/Tokyo`.

- A session belongs to the day it started on.
- A project's `id` stays when you rename or archive it. A project of an organisation gets another if the organisation merges it into one or closes: its sessions then carry the new `id`, and the old one is a 404.
- A unit is in the name: `worked_hours`, `duration_seconds`.
- An amount of money is a whole number of the currency's smallest unit, and `minor_units` says how many digits those are: with 2, `8500` is 85.00. Never add two currencies.
- Hours are rounded to the hundredth, each figure by itself, so parts can miss their sum by a few hundredths. An amount is its line's rounded hours times the rate, rounded half up to a whole unit, and a total is the sum of its lines.

## Every session of a year

A list of sessions comes 100 at a time. While `next_cursor` isn't null, send it back with the same parameters:

```python
import json, os, urllib.parse, urllib.request

def ask(path, **query):
    url = f"https://api.lifepete.com/api/v1/{path}?{urllib.parse.urlencode(query)}"
    key = {"Authorization": f"Bearer {os.environ['LIFEPETE_KEY']}"}
    with urllib.request.urlopen(urllib.request.Request(url, headers=key)) as answer:
        return json.load(answer)

query = {"start_date": "2026-01-01", "end_date": "2026-12-31"}
while True:
    page = ask("sessions", **query)
    for session in page["sessions"]:
        print(session["start"], session["project_name"], session["duration_seconds"])
    if not page["next_cursor"]:
        break
    query["cursor"] = page["next_cursor"]
```

## When something is refused

A refusal is JSON with a `code` for your script and a `detail` for you:

```json
{ "detail": "Project not found", "code": "NOT_FOUND" }
```

| What comes back | When |
|-----------------|------|
| 400 `INVALID_TIMEZONE` | `tz` is not the name of a time zone |
| 400 `UNKNOWN_HOLIDAY_REGION` | The holidays of a contract's region aren't known, so its figures can't be worked out |
| 401 `MISSING_TOKEN`, `INVALID_TOKEN` | No key, or one that has expired or was revoked |
| 403 `API_KEY_REQUIRED` | Something other than a key |
| 403 `API_KEY_PATH_FORBIDDEN` | A key sent to an address outside `/api/v1/` |
| 403 `ACCOUNT_SUSPENDED` | The account is suspended |
| 404 `NOT_FOUND` | No such address, no such project, or a project the key wasn't given |
| 409 `NOT_A_DAY_JOB`, `NO_CONTRACT`, `NO_VACATION_ENTITLEMENT` | The project has none of what was asked for |
| 409 `VACATION_YEAR_OUT_OF_RANGE`, `OUTSIDE_CONTRACT`, `MONTH_NOT_STARTED` | It has, but not for that year or month |
| 409 `CONTRACT_COUNTS_OTHER_PROJECTS` | A timesheet whose contract counts hours on projects the key wasn't given |
| 422 `VALIDATION_ERROR` | A parameter that can't be read. `fields` is a list of them, each with its name in `path` and the reason in `message` |
| 422 `INVALID_CURSOR` | A `cursor` that isn't from the answer before, or was sent with other parameters |
| 429 `RATE_LIMITED` | More than [[calls_key]] requests a minute with one key, or [[calls_account]] with all of yours. `Retry-After` says how many seconds to wait |

## What is promised

- **Nothing here goes, or changes its type or meaning, without a year's notice on this page.** What is there now stays.
- **New things can appear at any time**: an address, a parameter, a field, another word in a field that says one of a few, such as `kind`, `period` or `state`, a column at the end of a CSV file. Your script should ignore what it doesn't know.
- An address that is to go will be named here with its last day.

There are no such notices now.

## Addresses

The same as an [OpenAPI document](api.json), for tools that read one. Every address also takes `tz`.

[[routes]]

## The timesheet's cells

A figure is in hours with two decimals, and empty where the contract asks for none.

| Column | What is in it |
|--------|---------------|
| `date` | The day, or `brought forward` in the first row and `total` in the last |
| `weekday` | `Mon` to `Sun` |
| `expected`, `worked`, `difference` | The day's hours. `worked` is all that the contract counts: for this project's own, take off `worked_elsewhere` |
| `holiday` | A public holiday's name, or `company holiday` |
| `absence` | `day off`, or empty |
| `half_day` | `yes` or `no` on a day off |
| `adjustment` | `delta`, `reset` or `cap`, or empty |
| `adjusted` | What the adjustment moved the balance by |
| `balance` | The overtime balance at the end of the day |
| `worked_elsewhere` | How much of `worked` was on the organisation's other projects, where the contract counts those too |

In the `total` row, `holiday` and `absence` are numbers of days, so leave that row out when you count.
