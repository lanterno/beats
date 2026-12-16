"""What an assistant that signed in holds, and how it gets the next of it
(docs/mcp.md).

The person's approval is kept behind a code for a minute. The assistant
exchanges it for a pair: an access token, which the MCP server takes for an
hour, and a refresh token, which gets it another pair. Behind both is the
grant, an `McpToken` row like a pasted token's, so Settings lists and revokes
it, a sign-out everywhere ends it and it lapses when nobody uses it. Nothing
here works without its row, which the middleware reads on every call.

A refresh token is used once, and the one after it is worked out from it, so one
presented again gives the same next one and never a second line of them. That
is a lost answer as long as nothing it gave was presented, and two calls at once
for a minute. After that two hold it, one of them not the assistant, and the
grant goes.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from pymongo.asynchronous.database import AsyncDatabase

from beats.auth import account_access
from beats.auth.mcp_tokens import (
    ACCESS_PREFIX,
    CODE_PREFIX,
    MAX_MCP_TOKENS,
    MCP_TOKEN_PREFIX,
    REFRESH_PREFIX,
    following_token,
    hash_token,
    live_tokens,
    new_token,
)
from beats.auth.oauth import AuthorizationRequest, is_our_resource, proves
from beats.domain.models import READ, McpToken, OAuthCode, OAuthToken
from beats.infrastructure.oauth import MongoOAuthRepository
from beats.infrastructure.repositories import MongoMcpTokenRepository
from beats.settings import settings

CODE_SECONDS = 60
ACCESS_SECONDS = 60 * 60
REFRESH_GRACE_SECONDS = 60


class TokenRefused(Exception):
    """The token endpoint's refusal, in RFC 6749's words (§ 5.2)."""

    def __init__(self, error: str, description: str):
        super().__init__(description)
        self.error = error
        self.description = description


def _grant_refused(description: str) -> TokenRefused:
    return TokenRefused("invalid_grant", description)


async def new_code(
    db: AsyncDatabase,
    request: AuthorizationRequest,
    *,
    user_id: str,
    scopes: list[str],
    project_ids: list[str] | None,
    lifetime_days: int,
    tz: str | None,
    approved_at: datetime,
) -> str:
    """The code for what the person approved, bound to the request it was
    approved for."""
    code, code_hash = new_token(CODE_PREFIX)
    await MongoOAuthRepository(db).add_code(
        OAuthCode(
            code_hash=code_hash,
            user_id=user_id,
            client_id=request.client.client_id,
            name=request.client.client_name,
            redirect_uri=request.redirect_uri,
            code_challenge=request.code_challenge,
            scopes=scopes,
            project_ids=project_ids,
            lifetime_days=lifetime_days,
            tz=tz,
            approved_at=approved_at,
            expires_at=datetime.now(UTC) + timedelta(seconds=CODE_SECONDS),
        )
    )
    return code


async def _pair(
    db: AsyncDatabase,
    grant: McpToken,
    scopes: list[str],
    now: datetime,
    after: str | None = None,
) -> dict[str, object]:
    """A pair for a grant, as RFC 6749 § 5.1 has it: its first, or the one the
    refresh token `after` is exchanged for."""
    access, access_hash = new_token(ACCESS_PREFIX)
    if after is None:
        refresh, refresh_hash = new_token(REFRESH_PREFIX)
    else:
        refresh, refresh_hash = following_token(after, settings.jwt_secret)
    given_for = hash_token(after) if after else None
    ends = min(now + timedelta(seconds=ACCESS_SECONDS), grant.expires_at)
    grant_id = grant.id or ""
    await MongoOAuthRepository(db).add_tokens(
        OAuthToken(
            token_hash=access_hash,
            kind="access",
            grant_id=grant_id,
            user_id=grant.user_id,
            scopes=scopes,
            expires_at=ends,
            given_for=given_for,
        ),
        OAuthToken(
            token_hash=refresh_hash,
            kind="refresh",
            grant_id=grant_id,
            user_id=grant.user_id,
            expires_at=grant.expires_at,
            given_for=given_for,
        ),
    )
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int((ends - now).total_seconds()),
        "refresh_token": refresh,
        "scope": " ".join(scopes),
    }


async def _refuse_ended(db: AsyncDatabase, grant: McpToken) -> None:
    """Refuse for an account that is erased or suspended, or that signed out
    everywhere since. Read past the middleware's cache: what is given here
    lasts longer than it."""
    access = await account_access.lookup(db, grant.user_id)
    if (
        not access.exists
        or access.suspended
        or grant.revoked_by(access.assistants_valid_after)
        or grant.has_lapsed(datetime.now(UTC))
    ):
        raise _grant_refused("The person's permission is no longer in force")


def _refuse_other_resource(sent: dict[str, str]) -> None:
    if "resource" in sent and not is_our_resource(sent["resource"]):
        raise TokenRefused("invalid_target", "This server signs in to its own MCP server only")


async def exchange_code(
    db: AsyncDatabase, sent: dict[str, str], connected: Callable[[str], Awaitable[None]]
) -> dict[str, object]:
    """A code for the first pair, making the grant. The code is spent by the
    first call that presents it, whatever comes of that; presented again, it
    ends the grant it led to. `connected` is told whose account it now reads:
    here and not as the person approves, since until now it read nothing."""
    codes = MongoOAuthRepository(db)
    grants = MongoMcpTokenRepository(db.mcp_tokens)
    now = datetime.now(UTC)
    code_hash = hash_token(sent.get("code", ""))
    code = await codes.use_code(code_hash, now)
    if code is None:
        again = await codes.replay_code(code_hash)
        if again and again.grant_id:
            await grants.delete(again.grant_id, again.user_id)
        raise _grant_refused("The code is not known, or was used before")
    if now >= code.expires_at:
        raise _grant_refused("The code has expired")
    # A client of OAuth 2.1 sends no redirect_uri here; PKCE does its work.
    if (
        sent.get("client_id") != code.client_id
        or sent.get("redirect_uri", code.redirect_uri) != code.redirect_uri
        or not proves(sent.get("code_verifier", ""), code.code_challenge)
    ):
        raise _grant_refused("The code was given to another request")
    _refuse_other_resource(sent)
    grant = McpToken(
        user_id=code.user_id,
        name=code.name,
        # What no token hashes to, so that nothing can be presented for the row
        # itself, and a release from before assistants signed in finds none.
        token_hash=f"oauth:{code_hash}",
        created_at=code.approved_at,
        expires_at=code.approved_at + timedelta(days=code.lifetime_days),
        project_ids=code.project_ids,
        scopes=code.scopes,
        client_id=code.client_id,
        tz=code.tz,
    )
    await _refuse_ended(db, grant)
    # Counted when the person approved too; several approved at once would pass
    # that together.
    if len(await live_tokens(db, code.user_id)) >= MAX_MCP_TOKENS:
        raise _grant_refused("The person has as many assistants as an account holds")
    grant = await grants.create(grant)
    grant_id = grant.id or ""
    named = await codes.name_grant(code_hash, grant_id)
    if named is None or named.replayed:
        # Presented again while this ran, before there was a grant to end.
        await grants.delete(grant_id, grant.user_id)
        raise _grant_refused("The code was used twice")
    pair = await _pair(db, grant, grant.scopes, now)
    await connected(grant.user_id)
    return pair


async def refresh(db: AsyncDatabase, sent: dict[str, str]) -> dict[str, object]:
    """A refresh token for the next pair. The access token it replaces runs to
    its own hour."""
    tokens = MongoOAuthRepository(db)
    grants = MongoMcpTokenRepository(db.mcp_tokens)
    now = datetime.now(UTC)
    presented = sent.get("refresh_token", "")
    token = await tokens.get_token(hash_token(presented))
    grant = await grants.get(token.grant_id) if token and token.kind == "refresh" else None
    if grant is None or grant.client_id != sent.get("client_id"):
        raise _grant_refused("The refresh token is not known")
    _refuse_other_resource(sent)
    await _refuse_ended(db, grant)
    wanted = sent["scope"].split() if "scope" in sent else grant.scopes
    if not set(wanted) <= set(grant.scopes):
        raise TokenRefused("invalid_scope", "That is more than the person allowed")
    token = await tokens.use_refresh(hash_token(presented), now)
    if token is None or token.used_at is None:
        raise _grant_refused("The refresh token is not known")
    if token.answered and now - token.used_at > timedelta(seconds=REFRESH_GRACE_SECONDS):
        await grants.delete(grant.id or "", grant.user_id)
        raise _grant_refused("The refresh token was used before, so the assistant was disconnected")
    if token.given_for:
        await tokens.mark_answered(token.given_for)
    scopes = [s for s in grant.scopes if s == READ or s in wanted]
    return await _pair(db, grant, scopes, now, after=presented)


async def revoke(db: AsyncDatabase, sent: dict[str, str]) -> None:
    """RFC 7009, for either token: the grant goes, and with it all it gave. A
    token nothing knows is already what was asked for."""
    grants = MongoMcpTokenRepository(db.mcp_tokens)
    token = await MongoOAuthRepository(db).get_token(hash_token(sent.get("token", "")))
    grant = await grants.get(token.grant_id) if token else None
    if grant is None:
        return
    if grant.client_id != sent.get("client_id"):
        raise TokenRefused("invalid_client", "The token was given to another client")
    await grants.delete(grant.id or "", grant.user_id)


async def find_presented(db: AsyncDatabase, token: str) -> McpToken | None:
    """The row behind a token an assistant presents to the MCP server: a pasted
    one's own, or the grant of an access token, with what that token may do. A
    refresh token and a code are exchanged elsewhere and open nothing. An
    access token presented shows that the refresh it was given for was answered."""
    grants = MongoMcpTokenRepository(db.mcp_tokens)
    if token.startswith(MCP_TOKEN_PREFIX):
        return await grants.get_by_hash(hash_token(token))
    if not token.startswith(ACCESS_PREFIX):
        return None
    tokens = MongoOAuthRepository(db)
    access = await tokens.get_token(hash_token(token))
    # Its end is checked here too: the TTL index runs once a minute.
    if access is None or access.kind != "access" or datetime.now(UTC) >= access.expires_at:
        return None
    if access.given_for:
        await tokens.mark_answered(access.given_for)
    grant = await grants.get(access.grant_id)
    return grant.model_copy(update={"scopes": access.scopes}) if grant else None
