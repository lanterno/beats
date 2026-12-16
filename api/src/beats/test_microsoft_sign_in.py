"""Signing in with Microsoft, whose issuer is a template (`beats/auth/microsoft.py`). The
checks every ID token gets are `test_sso.py`'s."""

import httpx
import pytest

from beats.api.ways_in import provider_for
from beats.auth.github import GitHubSignIn
from beats.auth.microsoft import MicrosoftSignIn
from beats.auth.oidc import (
    OIDCIdentity,
    OIDCProvider,
    OIDCRejected,
    OIDCUnavailable,
    new_pkce_pair,
)
from beats.settings import OIDCProviderSettings
from fake_idp import REDIRECT_URI, FakeIdP

HOST = "https://login.microsoftonline.com"
TEMPLATE = f"{HOST}/{{tenantid}}/v2.0"
PERSONAL = "9188040d-6c67-4c5b-b112-36a304b66dad"
ACME, OTHER = "11111111-2222-4333-8444-555555555555", "99999999-2222-4333-8444-555555555555"


def of(directory: str) -> str:
    return f"{HOST}/{directory}/v2.0"


@pytest.fixture
def idp() -> FakeIdP:
    """Microsoft, with the key it publishes for every directory."""
    idp = FakeIdP(provider_id="microsoft", name="Microsoft")
    idp.discovery_issuer = TEMPLATE
    idp.jwks = [{**idp.jwks[0], "issuer": TEMPLATE}]
    return idp


def microsoft(idp: FakeIdP, issuer: str = of("common")) -> MicrosoftSignIn:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/.well-known/openid-configuration"):
            assert str(request.url).startswith(issuer)
            request.url = request.url.copy_with(path="/.well-known/openid-configuration")
        return idp.handle(request)

    return MicrosoftSignIn(idp.settings(issuer=issuer), transport=httpx.MockTransport(handle))


async def sign_in(idp: FakeIdP, issuer: str = of("common"), /, **claims) -> OIDCIdentity:
    provider = microsoft(idp, issuer)
    verifier, challenge = new_pkce_pair()
    url = await provider.authorization_url(
        redirect_uri=REDIRECT_URI, state="st", nonce="n-1", code_challenge=challenge
    )
    code = idp.issue_code(url, **claims)
    return await provider.redeem(
        code=code, code_verifier=verifier, redirect_uri=REDIRECT_URI, nonce="n-1"
    )


class TestAnyAccount:
    async def test_is_whose_it_is_in_its_own_directory(self, idp):
        ana = {"sub": "ana", "name": "Ana", "email": "ana@acme.test", "tid": ACME}
        assert await sign_in(idp, iss=of(ACME), **ana) == OIDCIdentity(
            provider="microsoft",
            issuer=of(ACME),
            subject="ana",
            name="Ana",
            email="ana@acme.test",
            managed=True,
        )

    async def test_a_personal_one_is_run_by_nobody_else(self, idp):
        idp.jwks[0]["issuer"] = of(PERSONAL)
        assert (await sign_in(idp, iss=of(PERSONAL), tid=PERSONAL)).managed is False

    async def test_its_address_is_never_kept_on_its_word(self, idp):
        """Whoever runs a directory writes any address into it."""
        ana = {"email": "ana@gmail.com", "email_verified": True, "hd": "gmail.com"}
        came = await sign_in(idp, **{"iss": of(ACME), "tid": ACME, **ana})
        assert came.keeps_address is False

    @pytest.mark.parametrize(
        ("iss", "tid"),
        [
            (of(ACME), OTHER),
            (TEMPLATE, "{tenantid}"),
            (of("common"), "common"),
            (f"https://evil.test/{ACME}/v2.0", ACME),
            (of(f"{ACME}/v2.0/{OTHER}"), f"{ACME}/v2.0/{OTHER}"),
            (of(ACME), None),
            (of(ACME), [ACME]),
        ],
    )
    async def test_no_issuer_but_its_own_directorys(self, idp, iss, tid):
        with pytest.raises(OIDCRejected):
            await sign_in(idp, iss=iss, tid=tid)

    @pytest.mark.parametrize("published_for", [of(PERSONAL), of(OTHER), None])
    async def test_a_key_published_for_another_directory_signs_for_none(self, idp, published_for):
        idp.jwks[0]["issuer"] = published_for
        with pytest.raises(OIDCRejected):
            await sign_in(idp, iss=of(ACME), tid=ACME)

    async def test_they_are_asked_which_account(self, idp):
        url = await microsoft(idp).authorization_url(
            redirect_uri=REDIRECT_URI, state="s", nonce="n", code_challenge="c"
        )
        assert httpx.URL(url).params["prompt"] == "select_account"


class TestOneCompanysOwn:
    """A deployment that configures its directory's issuer."""

    @pytest.fixture(autouse=True)
    def _its_own(self, idp):
        idp.discovery_issuer = of(ACME)

    async def test_lets_its_people_in(self, idp):
        assert (await sign_in(idp, of(ACME), iss=of(ACME), tid=ACME)).issuer == of(ACME)

    async def test_and_nobody_else(self, idp):
        with pytest.raises(OIDCRejected):
            await sign_in(idp, of(ACME), iss=of(OTHER), tid=OTHER)

    async def test_whose_document_names_another_is_misconfigured(self, idp):
        idp.discovery_issuer = TEMPLATE
        with pytest.raises(OIDCUnavailable):
            await sign_in(idp, of(ACME), iss=of(ACME), tid=ACME)


def test_the_providers_are_told_apart_by_their_issuer(idp):
    kinds = {
        "https://login.microsoftonline.com/common/v2.0": MicrosoftSignIn,
        "https://github.com/login/oauth": GitHubSignIn,
        "https://accounts.google.com": OIDCProvider,
    }
    own = "http://localhost:8080/auth/callback/test"
    for issuer, kind in kinds.items():
        entry = OIDCProviderSettings(
            id="test",
            name="Test",
            issuer=issuer,
            client_id="c",
            client_secret="s",
            redirect_uri=own,
        )
        assert type(provider_for(entry)) is kind
