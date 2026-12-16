"""Every account an address may mean, for the operator.

Two can carry one address: as a label that each of them typed, or spelled with
other capitals. So a mail from an address finds all of them, and says which one
has proved it, if any. The one place this is asked, for the lookup, the typed
confirmation (`operator/commands.py`) and the two scripts in `api/scripts/`.
"""

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.addresses import normal_form
from beats.domain.models import User
from beats.infrastructure.repositories import serialize_from_document
from beats.operator.reads import AccountMatch

_FIELDS = ["email", "emails", "created_at", "last_seen_on", "suspended_at"]


async def find_accounts(db: AsyncDatabase, address: str) -> list[AccountMatch]:
    """By the normal form, of the main address and of every proved one; the
    account that has proved it comes first. The main one is stored as it was
    typed, so this reads `users` whole and compares here: acceptable for one
    lookup, never for a list."""
    asked = normal_form(address)
    if not asked:
        return []
    users = [
        User(**serialize_from_document(doc))
        async for doc in db.users.find({}, projection=_FIELDS)
        if asked
        in (normal_form(doc.get("email", "")), *(one["address"] for one in doc.get("emails", [])))
    ]
    matches = [
        AccountMatch(
            id=user.id or "",
            email=user.email,
            proved=any(one.address == asked for one in user.emails),
            # Not the model's default, which would be now.
            created_at=user.created_at if "created_at" in user.model_fields_set else None,
            last_seen_on=user.last_seen_on,
            suspended=user.suspended,
        )
        for user in users
    ]
    return sorted(matches, key=lambda match: not match.proved)
