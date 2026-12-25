"""Unit tests for single sign-on — the OpenID Connect client and account mapping.

No database and no network: the provider is `fake_idp.FakeIdP` behind
`httpx.MockTransport`, signing real RS256 tokens, and the user store is a small
in-memory fake. The checks on the ID token are the security boundary of the
whole feature, so each one has a test that fails it on purpose.
"""

import time

import httpx
import pytest
from pymongo.errors import DuplicateKeyError

from beats.auth.oidc import (
    GOOGLE,
    OIDCIdentity,
    OIDCRejected,
    OIDCUnavailable,
    new_pkce_pair,
)
from beats.auth.sso_accounts import (
    SSOAccountService,
    SSOAlreadyLinked,
    SSOProviderLinked,
)
from beats.domain.addresses import normal_form
from beats.domain.models import LinkedIdentity, User
from beats.domain.ways_in import WayIn
from beats.settings import OIDCProviderSettings
from fake_idp import CLIENT_ID, ISSUER, REDIRECT_URI, FakeIdP


@pytest.fixture
def idp() -> FakeIdP:
    return FakeIdP()


async def sign_in(idp: FakeIdP, provider=None, **claims) -> OIDCIdentity:
    """The whole round trip: authorization URL, the provider's code, redemption."""
    provider = provider or idp.provider()
    verifier, challenge = new_pkce_pair()
    url = await provider.authorization_url(
        redirect_uri=REDIRECT_URI, state="st", nonce="n-1", code_challenge=challenge
    )
    code = idp.issue_code(url, **claims)
    return await provider.redeem(
        code=code, code_verifier=verifier, redirect_uri=REDIRECT_URI, nonce="n-1"
    )


async def redeem_token(idp: FakeIdP, id_token: str, nonce: str = "n-1") -> OIDCIdentity:
    """Redeem a code whose token response carries exactly `id_token`."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"id_token": id_token})
        return idp.handle(request)

    provider = idp.provider()
    provider._transport = httpx.MockTransport(handler)
    return await provider.redeem(
        code="c", code_verifier="v", redirect_uri=REDIRECT_URI, nonce=nonce
    )


class TestRoundTrip:
    async def test_signs_in_with_the_providers_subject(self, idp):
        identity = await sign_in(idp, sub="abc", name="Ada", email="ada@example.com")
        assert identity == OIDCIdentity(
            provider="test", issuer=ISSUER, subject="abc", name="Ada", email="ada@example.com"
        )

    async def test_the_authorization_url_carries_pkce_and_the_nonce(self, idp):
        url = await idp.provider().authorization_url(
            redirect_uri=REDIRECT_URI, state="st", nonce="nn", code_challenge="cc"
        )
        query = httpx.URL(url).params
        assert url.startswith(f"{ISSUER}/authorize?")
        assert query["code_challenge_method"] == "S256"
        assert (query["state"], query["nonce"], query["code_challenge"]) == ("st", "nn", "cc")
        assert query["scope"] == "openid email profile"

    async def test_a_used_code_is_refused(self, idp):
        provider = idp.provider()
        verifier, challenge = new_pkce_pair()
        url = await provider.authorization_url(
            redirect_uri=REDIRECT_URI, state="s", nonce="n-1", code_challenge=challenge
        )
        code = idp.issue_code(url)
        args = {
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": REDIRECT_URI,
            "nonce": "n-1",
        }
        await provider.redeem(**args)
        with pytest.raises(OIDCRejected):
            await provider.redeem(**args)

    async def test_a_claim_that_is_no_text_is_none(self, idp):
        """As a provider set up to send a list of them does: an account that kept it
        could not be read again."""
        came = await sign_in(idp, email=["ana@home.test"], name=7, preferred_username="ana")
        assert (came.email, came.name) == (None, "ana")

    async def test_google_asks_which_account(self, idp):
        idp.discovery_issuer = GOOGLE
        asked = {"redirect_uri": REDIRECT_URI, "state": "s", "nonce": "n", "code_challenge": "c"}
        url = await idp.provider(issuer=GOOGLE).authorization_url(**asked)
        assert httpx.URL(url).params["prompt"] == "select_account"

    async def test_the_wrong_verifier_is_refused(self, idp):
        provider = idp.provider()
        _, challenge = new_pkce_pair()
        url = await provider.authorization_url(
            redirect_uri=REDIRECT_URI, state="s", nonce="n-1", code_challenge=challenge
        )
        code = idp.issue_code(url)
        with pytest.raises(OIDCRejected):
            await provider.redeem(
                code=code, code_verifier="not-it", redirect_uri=REDIRECT_URI, nonce="n-1"
            )

    async def test_client_secret_post_when_basic_is_not_offered(self, idp):
        idp.auth_methods = ["client_secret_post"]
        await sign_in(idp)
        request = idp.token_requests[-1]
        assert "authorization" not in request.headers
        assert b"client_secret=s3cret" in request.content

    async def test_a_public_client_sends_no_secret(self, idp):
        await sign_in(idp, provider=idp.provider(client_secret=""))
        request = idp.token_requests[-1]
        assert "authorization" not in request.headers
        assert b"client_secret" not in request.content


class TestIdTokenChecks:
    async def test_another_audience_is_refused(self, idp):
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="n-1", aud="someone-else"))

    async def test_several_audiences_need_azp_naming_us(self, idp):
        aud = [CLIENT_ID, "other"]
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="n-1", aud=aud))
        ok = await redeem_token(idp, idp.id_token(sub="x", nonce="n-1", aud=aud, azp=CLIENT_ID))
        assert ok.subject == "x"

    async def test_another_issuer_is_refused(self, idp):
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="n-1", iss="https://evil.test"))

    async def test_an_expired_token_is_refused(self, idp):
        past = int(time.time()) - 3600
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="n-1", iat=past, exp=past + 60))

    async def test_another_sign_ins_nonce_is_refused(self, idp):
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="replayed"))

    async def test_a_token_without_a_nonce_is_refused(self, idp):
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x"))

    async def test_a_symmetric_algorithm_is_refused(self, idp):
        # Signed with the client secret: anyone holding it could mint one.
        import jwt

        now = int(time.time())
        forged = jwt.encode(
            {
                "iss": ISSUER,
                "aud": CLIENT_ID,
                "sub": "x",
                "nonce": "n-1",
                "iat": now,
                "exp": now + 60,
            },
            "s3cret-but-padded-to-32-bytes-for-hs256",
            algorithm="HS256",
            headers={"kid": "k1"},
        )
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, forged)

    async def test_an_unsigned_token_is_refused(self, idp):
        import base64
        import json

        def part(obj: dict) -> str:
            return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

        unsigned = f"{part({'alg': 'none'})}.{part({'iss': ISSUER, 'sub': 'x', 'nonce': 'n-1'})}."
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, unsigned)

    async def test_a_token_signed_by_another_key_is_refused(self, idp):
        from cryptography.hazmat.primitives.asymmetric import rsa

        idp.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(sub="x", nonce="n-1"))


class TestWhoSentTheBrowserBack:
    @pytest.mark.parametrize("advertised", [True, False])
    async def test_one_that_names_another_is_refused_whatever_it_advertises(self, idp, advertised):
        idp.advertises_iss = advertised
        await idp.provider().check_issuer(ISSUER)
        with pytest.raises(OIDCRejected):
            await idp.provider().check_issuer("https://elsewhere.test")

    async def test_one_left_out_is_refused_where_it_is_always_sent(self, idp):
        await idp.provider().check_issuer(None)
        idp.advertises_iss = True
        with pytest.raises(OIDCRejected):
            await idp.provider().check_issuer(None)


class TestKeys:
    async def test_a_rotated_key_is_fetched_once_more(self, idp):
        provider = idp.provider()
        await sign_in(idp, provider=provider)
        assert idp.jwks_fetches == 1

        # The provider rotates: tokens now name a key we haven't cached.
        from fake_idp import _jwk

        idp.kid = "k2"
        idp.jwks = [_jwk(idp.key, "k2")]
        original = idp.id_token
        idp.id_token = lambda **c: original(kid="k2", **c)
        identity = await sign_in(idp, provider=provider)
        assert identity.subject == "idp-user-1"
        assert idp.jwks_fetches == 2

    async def test_an_unknown_key_after_refetching_is_refused(self, idp):
        with pytest.raises(OIDCRejected):
            await redeem_token(idp, idp.id_token(kid="nope", sub="x", nonce="n-1"))

    async def test_no_kid_is_fine_with_a_single_published_key(self, idp):
        identity = await redeem_token(idp, idp.id_token(kid=None, sub="x", nonce="n-1"))
        assert identity.subject == "x"


class TestProviderTrouble:
    async def test_discovery_naming_another_issuer_is_unavailable(self, idp):
        idp.discovery_issuer = "https://elsewhere.test"
        with pytest.raises(OIDCUnavailable):
            await sign_in(idp)

    async def test_a_provider_that_is_down_is_unavailable(self, idp):
        def down(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused", request=request)

        provider = idp.provider()
        provider._transport = httpx.MockTransport(down)
        with pytest.raises(OIDCUnavailable):
            await provider.authorization_url(
                redirect_uri=REDIRECT_URI, state="s", nonce="n", code_challenge="c"
            )

    async def test_a_token_endpoint_error_is_unavailable_not_rejected(self, idp):
        idp.token_status = 502
        with pytest.raises(OIDCUnavailable):
            await sign_in(idp)

    @pytest.mark.parametrize("status", [200, 502])
    async def test_nor_is_an_answer_that_is_no_object(self, idp, status):
        provider = idp.provider()
        await provider.metadata()
        provider._transport = httpx.MockTransport(lambda _: httpx.Response(status, json=["x"]))
        with pytest.raises(OIDCUnavailable):
            await provider.redeem(code="c", code_verifier="v", redirect_uri=REDIRECT_URI, nonce="n")

    async def test_nor_is_a_client_secret_that_ran_out(self, idp):
        with pytest.raises(OIDCUnavailable):
            await sign_in(idp, provider=idp.provider(client_secret="last-years"))


class TestProviderSettings:
    def test_an_own_callback_is_the_web_apps_for_that_provider(self):
        base = {"id": "x", "name": "X", "client_id": "c", "issuer": ISSUER}
        OIDCProviderSettings(**base, redirect_uri="https://app.test/auth/callback/x")
        with pytest.raises(ValueError, match="/auth/callback/x"):
            OIDCProviderSettings(**base, redirect_uri="https://app.test/auth/callback/y")

    def test_issuer_must_be_https_except_on_localhost(self):
        base = {"id": "x", "name": "X", "client_id": "c"}
        with pytest.raises(ValueError, match="https"):
            OIDCProviderSettings(**base, issuer="http://idp.example.com")
        assert OIDCProviderSettings(**base, issuer="http://localhost:9000/").issuer == (
            "http://localhost:9000"
        )

    def test_scopes_must_include_openid(self):
        with pytest.raises(ValueError, match="openid"):
            OIDCProviderSettings(
                id="x", name="X", client_id="c", issuer=ISSUER, scopes="email profile"
            )


# Account mapping


class FakeUserRepo:
    """In-memory UserRepository, enough for the linking rules."""

    def __init__(self, users: list[User] | None = None):
        self._users: dict[str, User] = {}
        self._next = 1
        for u in users or []:
            self._insert(u)

    def _insert(self, user: User) -> User:
        if not user.id:
            user.id = f"u{self._next}"
            self._next += 1
        self._users[user.id] = user
        return user

    async def get_by_id(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    async def carrying(self, email: str) -> list[User]:
        return [u for u in self._users.values() if u.email == email]

    async def typed_as(self, address: str) -> list[User]:
        return [u for u in self._users.values() if normal_form(u.email) == address]

    async def get_by_proved_address(self, address: str) -> User | None:
        return next(
            (u for u in self._users.values() if any(e.address == address for e in u.emails)), None
        )

    async def get_by_identity(self, issuer: str, subject: str) -> User | None:
        return next(
            (
                u
                for u in self._users.values()
                if any(i.issuer == issuer and i.subject == subject for i in u.identities)
            ),
            None,
        )

    async def create(self, user: User) -> User:
        for i in user.identities:
            if await self.get_by_identity(i.issuer, i.subject):
                raise DuplicateKeyError("identity")
        return self._insert(user)

    async def update(self, user: User, *fields: str) -> User:
        kept = self._users[user.id or ""]
        self._users[user.id or ""] = kept.model_copy(update={f: getattr(user, f) for f in fields})
        return user

    async def add_identity(self, user_id: str, identity: LinkedIdentity) -> bool:
        kept = self._users.get(user_id)
        if kept is None or kept.identity_for(identity.provider) is not None:
            return False
        self._set_identities(user_id, [*kept.identities, identity])
        return True

    async def refresh_identity(self, user_id: str, identity: LinkedIdentity) -> None:
        kept = self._users[user_id].identities
        self._set_identities(
            user_id, [identity if i.subject == identity.subject else i for i in kept]
        )

    def _set_identities(self, user_id: str, identities: list[LinkedIdentity]) -> None:
        self._users[user_id] = self._users[user_id].model_copy(update={"identities": identities})

    async def count(self) -> int:
        return len(self._users)


class FakeWaysIn:
    """Every linked identity, none of them on its way out."""

    def __init__(self, repo: FakeUserRepo):
        self._repo = repo

    async def of(self, user_id: str) -> list[WayIn]:
        user = await self._repo.get_by_id(user_id)
        assert user is not None
        return [
            WayIn("provider", i.provider, i.linked_at, identity=(i.issuer, i.subject))
            for i in user.identities
        ]


def accounts(repo: FakeUserRepo) -> SSOAccountService:
    return SSOAccountService(repo, FakeWaysIn(repo))


def identity(
    subject: str = "sub-1",
    provider: str = "test",
    name: str | None = "Ada",
    email: str | None = "ada@example.com",
) -> OIDCIdentity:
    return OIDCIdentity(provider=provider, issuer=ISSUER, subject=subject, name=name, email=email)


def linked(subject: str = "sub-1", provider: str = "test") -> LinkedIdentity:
    return LinkedIdentity(provider=provider, issuer=ISSUER, subject=subject)


class TestWhoAnIdentityIs:
    async def test_the_account_it_is_linked_to(self):
        repo = FakeUserRepo([User(email="a@x.com", identities=[linked()])])
        user = await accounts(repo).known(identity())
        assert user
        assert user.email == "a@x.com"

    async def test_the_same_email_does_not_reach_an_existing_account(self):
        # Matching on the address is the account-takeover bug; it must not happen.
        repo = FakeUserRepo([User(email="ada@example.com")])
        assert await accounts(repo).known(identity()) is None

    async def test_signing_in_refreshes_what_the_provider_owns(self):
        made_by_it = User(email="a1@sso.invalid", identities=[linked()], sso_provisioned=True)
        renamed = identity(name="Ada L.", email="ada@new.example.com", provider="renamed")
        user = await accounts(FakeUserRepo([made_by_it])).known(renamed)
        assert user
        assert user.display_name == "Ada L."
        assert (user.identities[0].provider, user.identities[0].email) == (
            "renamed",
            "ada@new.example.com",
        )

    async def test_a_name_set_here_is_kept_when_the_provider_changes_its_own(self):
        sso = accounts(FakeUserRepo())
        made = await sso.make(identity(name="ada"), user_id="u-1")
        made.display_name = "Ada Lovelace"
        user = await sso.known(identity(name="ada-codes"))
        assert user
        assert user.display_name == "Ada Lovelace"

    async def test_the_provider_does_not_rename_an_account_it_did_not_create(self):
        repo = FakeUserRepo([User(email="a@x.com", display_name="Mine", identities=[linked()])])
        user = await accounts(repo).known(identity(name="Theirs"))
        assert user
        assert user.display_name == "Mine"

    async def test_nor_does_one_linked_to_an_account_that_another_created(self):
        sso = accounts(FakeUserRepo())
        made = await sso.make(identity(), user_id="u-1")
        assert made.id
        await sso.link(made.id, identity("sub-2", "second", name="ada"))
        user = await sso.known(identity("sub-2", "second", name="ada-codes"))
        assert user
        assert user.display_name == "Ada"


class TestWhatGoogleSaysOfAnAddress:
    """Whether it is taken as theirs without a code, and whether others run it."""

    @pytest.mark.parametrize(
        ("claims", "keeps", "managed"),
        [
            ({"email": "Ana@Gmail.com", "email_verified": True}, True, False),
            ({"email": "ana@gmail.com", "email_verified": False}, False, False),
            ({"email": "ana@gmail.com", "email_verified": "true"}, False, False),
            ({"email": "ana@work.test", "email_verified": True, "hd": "work.test"}, True, True),
            # Checked once, and whose it is today Google can't say.
            ({"email": "ana@home.test", "email_verified": True}, False, False),
            ({"email": "ana@gmail.com.test", "email_verified": True}, False, False),
            ({}, False, False),
        ],
    )
    async def test_at_google(self, idp, claims, keeps, managed):
        idp.discovery_issuer = GOOGLE
        came = await sign_in(idp, provider=idp.provider(issuer=GOOGLE), iss=GOOGLE, **claims)
        assert (came.keeps_address, came.managed) == (keeps, managed)

    async def test_no_other_provider_is_believed_like_that(self, idp):
        """Whatever it is called here."""
        idp.provider_id = "google"
        claims = {"email": "ana@gmail.com", "email_verified": True, "hd": "gmail.com"}
        came = await sign_in(idp, **claims)
        assert (came.keeps_address, came.managed) == (False, False)
        assert came.email_verified


class TestLink:
    async def test_links_a_new_identity(self):
        repo = FakeUserRepo([User(email="a@x.com")])
        user, _ = await accounts(repo).link("u1", identity())
        assert [i.subject for i in user.identities] == ["sub-1"]

    async def test_an_identity_on_another_account_is_refused(self):
        repo = FakeUserRepo([User(email="a@x.com", identities=[linked()]), User(email="b@x.com")])
        with pytest.raises(SSOAlreadyLinked):
            await accounts(repo).link("u2", identity())

    async def test_a_second_identity_at_the_same_provider_is_refused(self):
        repo = FakeUserRepo([User(email="a@x.com", identities=[linked("first")])])
        with pytest.raises(SSOProviderLinked):
            await accounts(repo).link("u1", identity("second"))

    async def test_nor_one_that_shares_its_subject_under_another_issuer(self):
        """Microsoft's provider is an issuer for each company."""
        elsewhere = linked().model_copy(update={"issuer": "https://other.test"})
        repo = FakeUserRepo([User(email="a@x.com", identities=[elsewhere])])
        with pytest.raises(SSOProviderLinked):
            await accounts(repo).link("u1", identity())

    async def test_identities_at_two_providers_sit_side_by_side(self):
        repo = FakeUserRepo([User(email="a@x.com", identities=[linked(provider="google")])])
        user, _ = await accounts(repo).link("u1", identity("sub-2", provider="work"))
        assert sorted(i.provider for i in user.identities) == ["google", "work"]
