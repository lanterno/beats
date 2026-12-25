#!/usr/bin/env python3
"""Erase an account, keeping each organisation's working-time record.

Usage:
  uv run python scripts/erase_account.py --id <account id> --yes
  uv run python scripts/erase_account.py <email>            # list matches, stop

The break-glass path beside the control plane's erasure job. It takes an
account **id**, since an address can mean two accounts. Given an address
instead, it lists every account that one matches, which of them has proved it,
and stops, so the operator picks the id with their eyes open. What is deleted and what is kept is
`beats.infrastructure.erasure`, and the promise it keeps is PRIVACY.md's.
Talks to the database the API's settings name (`DB_DSN`, `DB_NAME`).
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from beats.infrastructure.account_addresses import find_accounts
from beats.infrastructure.database import Database
from beats.infrastructure.erasure import erase_account
from beats.settings import settings


async def list_matches(email: str) -> int:
    await Database.connect(settings.db_dsn, settings.db_name)
    try:
        matches = await find_accounts(Database.get_db(), email)
    finally:
        await Database.disconnect()
    if not matches:
        print(f"no account matches the address {email}", file=sys.stderr)
        return 1
    for match in matches:
        if match.removed_at:
            standing = f"taken off it on {match.removed_at:%Y-%m-%d}"
        elif match.proved_at:
            standing = f"proved on {match.proved_at:%Y-%m-%d}"
        else:
            standing = "not proved"
        print(f"{match.id}  {match.email}  {standing}")
    print("rerun with: erase_account.py --id <account id> --yes", file=sys.stderr)
    return 0


async def erase(user_id: str) -> int:
    await Database.connect(settings.db_dsn, settings.db_name)
    try:
        db = Database.get_db()
        report = await erase_account(db, user_id, actor_kind="operator")
    finally:
        await Database.disconnect()
    print(f"erased {user_id}")
    for name, count in sorted(report.deleted.items()):
        print(f"  deleted {count:>6}  {name}")
    for name, count in sorted(report.retained.items()):
        print(f"  kept    {count:>6}  {name}  (an organisation's record)")
    if report.requests_closed:
        print(f"  closed  {report.requests_closed:>6}  erasure_requests  (as erased)")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "--id" and argv[3] == "--yes":
        return asyncio.run(erase(argv[2]))
    if len(argv) == 2 and not argv[1].startswith("--"):
        return asyncio.run(list_matches(argv[1]))
    print(
        "usage: erase_account.py --id <account id> --yes | erase_account.py <email>",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
