#!/usr/bin/env python
"""Write a backup file of a made-up freelancer: two clients, three projects billed to them
and a month of evening sessions, for an account whose report link is the sample a visitor
opens.

    uv run python scripts/sample_freelancer.py OUT.json [--month YYYY-MM] [--tz Europe/Zurich]

Import the file in Settings → Data & API, then share the month on the Clients page. The
month is the one before today unless `--month` names another that has ended, and `--tz` is
the zone the evenings are in: the zone of the browser that makes the link. The ids come
from the names and the days and the rates start on the same day in every file, so a later
month's file adds its sessions to the same clients and projects and leaves the months
before as they read, and the same file twice doubles nothing.

The file belongs in no build and never under `ui/public`, which everybody's own copy
carries. The script reaches no database and no server.

This is the freelance half of the person in the home page's pictures
(`ui/scripts/home-pictures.mjs`), and a change to the clients, rates or sessions is made in
both. Two things differ, and neither moves Studio Kite's figures: Online shop has evenings
of its own here (slot 2), and the rates start on 1 January 2026 whenever this is run, where
there they start in the year of the run.
`src/test_api_reports.py` holds November 2026 to the figures the home page states.
"""

import argparse
import json
import sys
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from beats.domain.billing import ClientBilling, assemble_client
from beats.domain.models import (
    Beat,
    BillingTerm,
    Client,
    Project,
    ProjectBilling,
    ProjectKind,
    RateTerm,
)

# A client, its rate an hour in cents, and its projects: name, colour, and which of every
# five working days has an evening on it.
CLIENTS = (
    ("Studio Kite", 9500, (("Website", "#e08a6d", 0), ("Newsletter", "#a78bca", 1))),
    ("Harbour Books", 8000, (("Online shop", "#4f9d8a", 2),)),
)
# The day the rates and the billing start, in every file: an import replaces a client's
# rates, so a day that moved with the month would price nothing of the months before it.
SINCE = date(2026, 1, 1)
Records = tuple[list[Client], list[Project], list[ProjectBilling], list[Beat]]


def wobble(n: int, spread: int) -> int:
    """The same small difference for the same day, on every run (people.mjs)."""
    return ((n * 37 + 11) % (2 * spread + 1)) - spread


def _id(kind: str, *parts: str) -> str:
    """An id of the shape the API issues, the same for the same thing in every file."""
    return sha256("\x1f".join(("sample-freelancer", kind, *parts)).encode()).hexdigest()[:24]


def _after(month: date) -> date:
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def records(month: date, tz: ZoneInfo) -> Records:
    """The clients, their projects, each project's billing and the month's sessions."""
    days = [
        month + timedelta(days=n)
        for n in range((_after(month) - month).days)
        if (month + timedelta(days=n)).weekday() < 5
    ]
    clients, projects, billings, beats = [], [], [], []
    for client_name, rate, billed in CLIENTS:
        client_id = _id("client", client_name)
        clients.append(
            Client(
                id=client_id,
                name=client_name,
                contact_name=None,
                contact_email=None,
                currency="EUR",
                rates=[RateTerm(effective_from=SINCE, rate_minor=rate)],
                created_at=datetime.combine(SINCE, time(12), UTC),
            )
        )
        for name, color, slot in billed:
            project_id = _id("project", name)
            projects.append(
                Project(id=project_id, name=name, color=color, kind=ProjectKind.FREELANCE)
            )
            billings.append(
                ProjectBilling(
                    project_id=project_id,
                    client_id=client_id,
                    terms=[BillingTerm(effective_from=SINCE, billable=True)],
                )
            )
            for n, day in enumerate(days):
                if n % 5 != slot:
                    continue
                # 18:00 on the local clock, give or take twenty minutes, for two and a half
                # hours, give or take three quarters of one.
                local = datetime.combine(day, time(18), tz) + timedelta(minutes=wobble(n, 20))
                start = local.astimezone(UTC)
                beats.append(
                    Beat(
                        id=_id("session", name, day.isoformat()),
                        project_id=project_id,
                        start=start,
                        end=start + timedelta(minutes=150 + 5 * wobble(n, 9)),
                    )
                )
    return clients, projects, billings, sorted(beats, key=lambda beat: beat.start)


def backup(month: date, tz: ZoneInfo) -> dict:
    """The file, with the keys `GET /api/export/full` writes and the lists it has no use
    for left empty."""
    clients, projects, billings, beats = records(month, tz)
    return {
        "exported_at": datetime.combine(_after(month), time(12), UTC).isoformat(),
        "version": "1.5",
        "projects": [p.model_dump(mode="json") for p in projects],
        "beats": [b.model_dump(mode="json") for b in beats],
        "absences": [],
        "balance_adjustments": [],
        "clients": [c.model_dump(mode="json") for c in clients],
        "project_billing": [b.model_dump(mode="json") for b in billings],
        "billable_overrides": [],
        "billing_budgets": [],
        "assistant_notes": [],
        "biometric_days": [],
    }


def report(month: date, tz: ZoneInfo) -> ClientBilling:
    """What the first client's report says of the month, by the arithmetic the API runs."""
    clients, projects, billings, beats = records(month, tz)
    return assemble_client(
        clients[0],
        [billing for billing in billings if billing.client_id == clients[0].id],
        {project.id: project for project in projects if project.id is not None},
        beats,
        {},
        month,
        _after(month) - timedelta(days=1),
        tz,
    )


def _month(text: str) -> date:
    return date.fromisoformat(f"{text}-01")


def _zone(text: str) -> ZoneInfo:
    try:
        return ZoneInfo(text)
    # OSError: a name that is a directory of the tz database, as "Europe" is.
    except ZoneInfoNotFoundError, ValueError, OSError:
        raise argparse.ArgumentTypeError(f"no time zone is called {text!r}") from None


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("out", metavar="OUT.json", type=Path)
    parser.add_argument(
        "--month", metavar="YYYY-MM", type=_month, help="default: the month before today"
    )
    parser.add_argument(
        "--tz", metavar="ZONE", default="Europe/Zurich", type=_zone, help="default: Europe/Zurich"
    )
    args = parser.parse_args(argv)
    today = datetime.now(args.tz).date()
    month = args.month or (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    if _after(month) > today:
        print(f"{month:%B %Y} has not ended in {args.tz.key}.", file=sys.stderr)
        return 2
    if month < SINCE:
        print(f"Nothing is billed before {SINCE:%B %Y}, when the rates start.", file=sys.stderr)
        return 2
    file = backup(month, args.tz)
    args.out.write_text(json.dumps(file, indent=2) + "\n")
    kite = report(month, args.tz)
    amount = Decimal(kite.amount_minor).scaleb(-kite.minor_units)
    print(f"{args.out}: {len(file['beats'])} sessions in {month:%B %Y}, {args.tz.key}.")
    print(
        f"{kite.name}: {kite.billable_hours} h billable, "
        f"{amount:,.{kite.minor_units}f} {kite.currency}, in {len(kite.entries)} sessions."
    )
    print(f"https://lifepete.com/clients?month={month:%Y-%m}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
