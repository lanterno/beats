#!/usr/bin/env python3
"""Suspend or unsuspend an account, or sign it out everywhere.

Usage:
  uv run python scripts/suspend_account.py <account id> suspend --kind abuse --reason "..." --yes
  uv run python scripts/suspend_account.py <account id> unsuspend --yes
  uv run python scripts/suspend_account.py <account id> sign-out --yes
  uv run python scripts/erase_account.py <email>            # list the ids an address matches

The break-glass path beside the control plane's account commands
(docs/backoffice.md § Commands): both drive
`beats.domain.accounts.AccountService`, so the rule lives once. Enforcement is
the API middleware's cached lookup, so a change here takes effect on every
instance within its TTL (30 seconds). The reason is the operator's own and is
never shown to the person. Talks to the database the API's settings name
(`DB_DSN`, `DB_NAME`, from the environment or `api/.env`).
"""

import argparse
import asyncio
import sys
from pathlib import Path

from bson.errors import InvalidId

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from beats.domain.accounts import AccountNotFound, AccountService
from beats.domain.models import SuspensionKind
from beats.infrastructure.database import Database
from beats.infrastructure.repositories import MongoUserRepository
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import settings


async def run(user_id: str, args: argparse.Namespace) -> int:
    await Database.connect(settings.db_dsn, settings.db_name)
    try:
        db = Database.get_db()
        service = AccountService(MongoUserRepository(db.users), removals=MongoWaysIn(db, ()))
        if args.action == "suspend":
            await service.suspend(
                user_id,
                kind=SuspensionKind(args.kind),
                reason=args.reason,
                by="script",
            )
            print(f"suspended {user_id} ({args.kind})")
        elif args.action == "unsuspend":
            await service.unsuspend(user_id)
            print(f"unsuspended {user_id}")
        else:
            await service.sign_out_everywhere(user_id)
            print(f"signed {user_id} out everywhere, assistants included (devices stay paired)")
    except AccountNotFound, InvalidId:
        print(f"no account has the id {user_id}", file=sys.stderr)
        return 1
    finally:
        await Database.disconnect()
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Suspend or unsuspend an account, or sign it out everywhere."
    )
    parser.add_argument("user_id", help="the account's id, not its address")
    sub = parser.add_subparsers(dest="action", required=True)

    suspend = sub.add_parser("suspend")
    suspend.add_argument(
        "--kind",
        choices=[k.value for k in SuspensionKind if k is not SuspensionKind.ERASURE],
        default=SuspensionKind.ABUSE.value,
        help="erasure suspensions belong to the erasure job, not this script",
    )
    suspend.add_argument("--reason", required=True, help="for the record; never shown")
    suspend.add_argument("--yes", action="store_true")

    for name in ("unsuspend", "sign-out"):
        p = sub.add_parser(name)
        p.add_argument("--yes", action="store_true")

    args = parser.parse_args(argv[1:])
    if not args.yes:
        print("refusing without --yes", file=sys.stderr)
        return 2
    return asyncio.run(run(args.user_id, args))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
