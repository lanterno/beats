"""Signing in with GitHub, against `src/fake_github.py`: whose a sign-in is and what is
made of its refusals, where `test_sso.py` has an ID token's checks."""

import httpx
import pytest

from beats.auth.github import GITHUB
from beats.auth.oidc import OIDCIdentity, OIDCRejected, OIDCUnavailable, new_pkce_pair
from fake_github import CALLBACK, FakeGitHub


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


async def sign_in(github: FakeGitHub, *, verifier: str | None = None, **config) -> OIDCIdentity:
    provider = github.provider(**config)
    ours, challenge = new_pkce_pair()
    url = await provider.authorization_url(
        redirect_uri=CALLBACK, state="st", nonce="n-1", code_challenge=challenge
    )
    code = github.issue_code(url)
    return await provider.redeem(
        code=code, code_verifier=verifier or ours, redirect_uri=CALLBACK, nonce="n-1"
    )


class TestWhoItIs:
    async def test_the_account_by_its_number(self, github):
        assert await sign_in(github) == OIDCIdentity(
            provider="github",
            issuer=GITHUB,
            subject="583231",
            name="Ana",
            email="ana@home.test",
            email_verified=True,
        )

    async def test_a_username_somebody_else_took_is_not_the_same_person(self, github):
        before = await sign_in(github)
        github.user = {"id": 7, "login": "ana", "name": "Ana"}
        assert (await sign_in(github)).subject != before.subject

    async def test_one_without_a_name_goes_by_the_username(self, github):
        github.user["name"] = None
        assert (await sign_in(github)).name == "ana"

    async def test_an_address_is_never_kept_on_its_word(self, github):
        """Not even Gmail's, which Google's own word is enough for."""
        github.emails = [{"email": "ana@gmail.com", "primary": True, "verified": True}]
        identity = await sign_in(github)
        assert identity.email == "ana@gmail.com"
        assert identity.keeps_address is False

    async def test_an_address_it_has_not_checked_is_said_to_be_one(self, github):
        github.emails = [{"email": "ana@home.test", "primary": True, "verified": False}]
        identity = await sign_in(github)
        assert (identity.email, identity.email_verified) == ("ana@home.test", False)

    async def test_an_employers_account_is_known_by_its_short_code(self, github):
        assert (await sign_in(github)).managed is False
        github.user["login"] = "ana_acme"
        assert (await sign_in(github)).managed is True

    @pytest.mark.parametrize("status", [403, 404])
    async def test_an_app_that_may_not_read_addresses_still_signs_in(self, github, status):
        github.statuses["/user/emails"] = status
        identity = await sign_in(github)
        assert (identity.subject, identity.email) == ("583231", None)


class TestRefusals:
    """Each comes with a 200."""

    async def test_the_wrong_verifier(self, github):
        with pytest.raises(OIDCRejected):
            await sign_in(github, verifier=new_pkce_pair()[0])

    async def test_an_address_not_confirmed_there_says_what_to_do(self, github):
        github.refuses = "unverified_user_email"
        with pytest.raises(OIDCRejected) as refused:
            await sign_in(github)
        assert "confirmed your email" in (refused.value.tell or "")

    async def test_our_own_client_is_not_the_persons_to_mend(self, github):
        with pytest.raises(OIDCUnavailable):
            await sign_in(github, client_secret="ran out")

    @pytest.mark.parametrize("user", [{"login": "ana"}, {"id": None}, {"id": True}, []])
    async def test_a_user_without_a_number_is_nobody(self, github, user):
        github.user = user
        with pytest.raises(OIDCUnavailable):
            await sign_in(github)

    @pytest.mark.parametrize("path", ["/user", "/user/emails"])
    async def test_a_read_that_fails(self, github, path):
        github.statuses[path] = 502
        with pytest.raises(OIDCUnavailable):
            await sign_in(github)


class TestTheClient:
    async def test_the_browser_is_sent_with_the_challenge(self, github):
        url = httpx.URL(
            await github.provider().authorization_url(
                redirect_uri=CALLBACK, state="st", nonce="n-1", code_challenge="cc"
            )
        )
        assert str(url).startswith(f"{GITHUB}/authorize?")
        assert (url.params["code_challenge"], url.params["state"]) == ("cc", "st")
        # A GitHub App's permissions are its own: asking for a scope would do nothing.
        assert "scope" not in url.params

    async def test_another_issuers_answer_is_refused_and_a_missing_one_let_by(self, github):
        provider = github.provider()
        await provider.check_issuer(GITHUB)
        await provider.check_issuer(None)
        with pytest.raises(OIDCRejected):
            await provider.check_issuer("https://accounts.google.com")

    @pytest.mark.parametrize("missing", ["client_secret", "redirect_uri"])
    def test_one_without_a_secret_or_its_own_callback_is_refused(self, github, missing):
        with pytest.raises(ValueError, match="GitHub needs"):
            github.provider(**{missing: ""})
