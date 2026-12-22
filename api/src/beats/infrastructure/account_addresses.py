"""Every account an address may mean, for the operator.

Two can carry one address: as a label that each of them typed, or spelled with
other capitals. So a mail from an address finds all of them, and says which one
has proved it, if any. An account it was taken off in the last 30 days is found too:
a stranger may have done that, and its owner writes in from it. The one place this is
asked, for the lookup, the typed confirmation (`operator/commands.py`), the two
scripts in `api/scripts/`, and an erasure, which clears what is said of an address
only where it is nobody else's.
"""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.addresses import KEPT_AFTER, normal_form
from beats.domain.models import User
from beats.domain.utils import normalize_tz
from beats.infrastructure.operator_usage import has_finished
from beats.infrastructure.repositories import serialize_from_document
from beats.operator.reads import AccountAddress, AccountMatch

_FIELDS = [
    "email",
    "emails",
    "identities",
    "created_at",
    "last_seen_on",
    "sso_provisioned",
    "suspended_at",
]


async def _taken_off(db: AsyncDatabase, query: dict[str, str]) -> dict[str, AccountAddress]:
    """By account and address, those kept since they were taken off, though some may
    be back."""
    since = datetime.now(UTC) - KEPT_AFTER
    return {
        f"{row['user_id']} {row['address']}": AccountAddress(
            address=row["address"],
            proved_at=normalize_tz(row["proved_at"]) if row["proved_at"] else None,
            removed_at=normalize_tz(row["removed_at"]),
        )
        async for row in db.former_addresses.find({**query, "removed_at": {"$gt": since}})
    }


def _on_account(user: User) -> list[AccountAddress]:
    """The main one, where it was only typed, comes last."""
    there = [
        AccountAddress(address=one.address, proved_at=one.proved_at, removed_at=None)
        for one in sorted(user.emails, key=lambda one: one.proved_at)
    ]
    typed = normal_form(user.email)
    if typed and all(one.address != typed for one in there):
        there.append(AccountAddress(address=typed, proved_at=None, removed_at=None))
    return there


async def addresses_of(db: AsyncDatabase, account: dict[str, Any]) -> list[AccountAddress]:
    """Those on the account and those lately taken off, of its document."""
    there = _on_account(User(**serialize_from_document(account)))
    on_it = {one.address for one in there}
    gone = await _taken_off(db, {"user_id": str(account["_id"])})
    return there + sorted(
        (one for one in gone.values() if one.address not in on_it),
        key=lambda one: str(one.removed_at),
    )


async def theirs_alone(
    db: AsyncDatabase, user_id: str, also: Iterable[str] = ()
) -> tuple[set[str], set[str]]:
    """The account's addresses that no other account carries, those it proved and lately
    took off included, and the same of `also`, which somebody else knew it by. One it has
    proved is its own, whoever else typed it."""
    account = (
        await db.users.find_one({"_id": ObjectId(user_id)}) if ObjectId.is_valid(user_id) else None
    )
    on_it = await addresses_of(db, account) if account else []
    proved = {one.address for one in on_it if one.proved_at and not one.removed_at}
    asked = {one.address for one in on_it if one.proved_at or not one.removed_at}
    known_by = {normal_form(address) for address in also} - {""}
    alone = set(proved)
    for address in (asked | known_by) - proved:
        if all(match.id == user_id for match in await find_accounts(db, address)):
            alone.add(address)
    return asked & alone, known_by & alone


async def find_accounts(db: AsyncDatabase, address: str) -> list[AccountMatch]:
    """By the normal form, of the main address, of every proved one and of those
    lately taken off; the account that has proved it comes first. The main one is
    stored as it was typed, so this reads `users` whole and compares here: acceptable
    for one lookup, never for a list."""
    asked = normal_form(address)
    if not asked:
        return []
    gone = await _taken_off(db, {"address": asked})
    matches = []
    async for doc in db.users.find({}, projection=_FIELDS):
        there = (normal_form(doc.get("email", "")), *(a["address"] for a in doc.get("emails", [])))
        if asked not in there and f"{doc['_id']} {asked}" not in gone:
            continue
        user = User(**serialize_from_document(doc))
        found = (
            next((one for one in _on_account(user) if one.address == asked), None)
            or gone[f"{user.id} {asked}"]
        )
        matches.append(
            AccountMatch(
                id=user.id or "",
                email=user.email,
                proved=found.proved_at is not None and found.removed_at is None,
                proved_at=found.proved_at,
                removed_at=found.removed_at,
                # Not the model's default, which would be now.
                created_at=user.created_at if "created_at" in user.model_fields_set else None,
                last_seen_on=user.last_seen_on,
                suspended=user.suspended,
                finished=await has_finished(db, doc),
            )
        )
    return sorted(matches, key=lambda match: (not match.proved, match.removed_at is not None))
