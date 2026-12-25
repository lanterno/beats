"""The audit rows of an organisation that no member's act writes."""

from datetime import UTC, datetime

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import ActorKind


async def record_org_audit(
    db: AsyncDatabase,
    organisation_id: str,
    event: str,
    *,
    actor_kind: ActorKind,
    subject_user_id: str | None = None,
    project_id: str | None = None,
    at: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    """The one writer for an audit row whose actor is not a member: erasure's
    tombstoning and the retention purge write through it (`system` when run by
    hand, `operator` when the job runner runs them), so the kind cannot be
    forgotten the way the raw inserts used to leave it implied."""
    await db.org_audit.insert_one(
        {
            "organisation_id": organisation_id,
            "at": at or datetime.now(UTC).isoformat(),
            "actor_user_id": None,
            "actor_kind": actor_kind,
            "event": event,
            "subject_user_id": subject_user_id,
            "project_id": project_id,
            "details": dict(details or {}),
        }
    )
