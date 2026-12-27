"""How an organisation's documents are read and written, for the modules its
persistence is in, and which collections hold its members' own rows.
"""

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pydantic import BaseModel
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.asynchronous.database import AsyncDatabase

from beats.infrastructure.repositories import serialize_from_document, serialize_to_document


def oid_or_none(value: str) -> ObjectId | None:
    try:
        return ObjectId(value)
    except InvalidId, TypeError:
        return None


def load_document[T: BaseModel](model: type[T], doc: dict[str, Any]) -> T:
    return model(**serialize_from_document(doc))


def dump_document(model: BaseModel) -> dict[str, Any]:
    return serialize_to_document(model.model_dump(mode="json", exclude_none=True))


def member_row_collections(db: AsyncDatabase) -> tuple[tuple[str, AsyncCollection], ...]:
    """The three collections of a member's own rows that can carry an
    organisation's stamp. One list, so the merge, the hand-back, the wipe
    and the retention purge agree on what "the rows" means."""
    return (
        ("beats", db.timeLogs),
        ("absences", db.absences),
        ("adjustments", db.balance_adjustments),
    )
