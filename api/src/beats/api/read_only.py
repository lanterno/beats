"""An organisation whose seats are not paid for is read-only
(docs/organisations.md, decision 40): the one gate, on both routers under
`/api/organisations`.

It refuses every write there by where it sits, so a route added later is refused
without anybody remembering to. What stays open is `ALWAYS_OPEN`. A route whose
path names no organisation is not seen here: making one, which is no matter, and
joining one, which `OrganisationService.join` refuses itself.
"""

from fastapi import Request

from beats.api.dependencies import CurrentUserId, OrganisationServiceDep
from beats.domain.exceptions import OrganisationReadOnly

_ORGANISATION = "/api/organisations/{organisation_id}"

# What an unpaid organisation can still do: end, and get back within the seats
# that are free, by letting people go. A role can be changed so that the one
# owner can hand it on and leave. And somebody can take back a day off they asked
# for, which needs no answer. Paying comes here once it can be done.
ALWAYS_OPEN = frozenset(
    {
        ("POST", f"{_ORGANISATION}/leave"),
        ("POST", f"{_ORGANISATION}/close"),
        ("DELETE", f"{_ORGANISATION}/close"),
        ("DELETE", _ORGANISATION),
        ("PATCH", f"{_ORGANISATION}/members/{{member_user_id}}"),
        ("DELETE", f"{_ORGANISATION}/members/{{member_user_id}}"),
        ("DELETE", f"{_ORGANISATION}/absence-requests/{{request_id}}"),
    }
)


async def refuse_read_only(
    request: Request, user_id: CurrentUserId, service: OrganisationServiceDep
) -> None:
    if request.method in ("GET", "HEAD"):
        return
    organisation_id = request.path_params.get("organisation_id")
    if organisation_id is None:
        return
    if (request.method, request.scope["route"].path) in ALWAYS_OPEN:
        return
    organisation = await service.store.get_organisation(organisation_id)
    if organisation is None or organisation.read_only_since is None:
        return
    membership = await service.store.membership(organisation_id, user_id)
    if membership is None or not membership.active:
        return  # the route answers 404, as for an organisation that is none
    raise OrganisationReadOnly(organisation.name)
