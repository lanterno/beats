"""GitHub as far as signing in goes, for the tests: a page that sends the browser back with
a code, a token endpoint that refuses with a 200, as the real one does, and the two reads
its token is good for."""

import base64
import hashlib
import secrets
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from beats.auth.github import GITHUB, GitHubSignIn
from beats.settings import OIDCProviderSettings

CALLBACK = "http://localhost:8080/auth/callback/github"
CLIENT_ID, CLIENT_SECRET = "Iv23-test", "s3cret"


class FakeGitHub:
    def __init__(self) -> None:
        self.user: dict[str, Any] = {"id": 583231, "login": "ana", "name": "Ana"}
        self.emails: Any = [
            {"email": "old@home.test", "primary": False, "verified": True},
            {"email": "ana@home.test", "primary": True, "verified": True},
        ]
        # Set to make the token endpoint refuse with it, and a read answer with a status.
        self.refuses: str | None = None
        self.statuses: dict[str, int] = {}
        self.codes: dict[str, dict[str, str]] = {}
        # What each browser was sent with.
        self.asked: list[dict[str, str]] = []
        self.tokens: set[str] = set()

    def provider(self, **overrides: Any) -> GitHubSignIn:
        fields: dict[str, Any] = {
            "id": "github",
            "name": "GitHub",
            "issuer": GITHUB,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "redirect_uri": CALLBACK,
        }
        config = OIDCProviderSettings(**{**fields, **overrides})
        return GitHubSignIn(config, transport=httpx.MockTransport(self.handle))

    def issue_code(self, authorize_url: str) -> str:
        """What the browser comes back with, once the person said yes."""
        code = secrets.token_urlsafe(16)
        asked = {k: v[0] for k, v in parse_qs(urlparse(authorize_url).query).items()}
        self.asked.append(asked)
        self.codes[code] = asked
        return code

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = f"{request.url.scheme}://{request.url.host}{request.url.path}"
        if url == f"{GITHUB}/access_token":
            answer = self._token(request)
            if request.headers["accept"] == "application/json":
                return httpx.Response(200, json=answer)
            return httpx.Response(200, text=urlencode(answer))
        reads = {"https://api.github.com/user": self.user}
        reads["https://api.github.com/user/emails"] = self.emails
        if url not in reads:
            return httpx.Response(404)
        if request.headers["authorization"].removeprefix("Bearer ") not in self.tokens:
            return httpx.Response(401, json={"message": "Bad credentials"})
        status = self.statuses.get(request.url.path, 200)
        return httpx.Response(status, json=reads[url] if status == 200 else {"message": "no"})

    def _token(self, request: httpx.Request) -> dict[str, Any]:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if self.refuses:
            return {"error": self.refuses}
        if (form.get("client_id"), form.get("client_secret")) != (CLIENT_ID, CLIENT_SECRET):
            return {"error": "incorrect_client_credentials"}
        asked = self.codes.pop(form["code"], None)
        digest = hashlib.sha256(form["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if asked is None or challenge != asked["code_challenge"]:
            return {"error": "bad_verification_code"}
        if form["redirect_uri"] != asked["redirect_uri"]:
            return {"error": "redirect_uri_mismatch"}
        token = f"ghu_{secrets.token_hex(8)}"
        self.tokens.add(token)
        return {"access_token": token, "token_type": "bearer", "scope": ""}
