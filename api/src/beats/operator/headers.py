"""What the back office tells the browser on every answer (docs/backoffice.md
§ Deployment): run this page's own script and no other, and let nobody frame it.

This site can suspend and erase accounts, so a script that got onto a page, or a
page drawn under somebody else's button, would act as the operator. The public
web app sends its headers from its host (`ui/firebase.json`); this one is served
by the app itself, so the app sends them.

Google Fonts are the two hosts named: the page's faces come from there. A page
that starts to need another host shows as an error in the browser's console,
which the back office's browser test (`backoffice/e2e`) fails on.
"""

import base64
import hashlib
from html.parser import HTMLParser

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class _Written(HTMLParser):
    """The scripts written into a page itself, not those it fetches."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.scripts: list[str] = []
        self._inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inside = tag == "script" and "src" not in dict(attrs)
        if self._inside:
            self.scripts.append("")

    def handle_data(self, data: str) -> None:
        if self._inside:
            self.scripts[-1] += data

    def handle_endtag(self, tag: str) -> None:
        self._inside = False


def content_policy(index_html: str) -> str:
    """The policy for a page, with the hash of each script written into it: worked
    out from the built page, so that an edit to one cannot stop it from running."""
    written = _Written()
    written.feed(index_html)
    written.close()
    hashes = [
        f"'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}'"
        for script in written.scripts
    ]
    return "; ".join(
        [
            "default-src 'none'",
            " ".join(["script-src 'self'", *hashes]),
            "style-src 'self' https://fonts.googleapis.com",
            "font-src https://fonts.gstatic.com",
            "img-src 'self'",
            "connect-src 'self'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ]
    )


class BrowserHeaders:
    """Adds them to every answer of the app it stands round: a refusal and a
    crash too."""

    def __init__(self, app: ASGIApp, policy: str):
        self._app = app
        self._policy = policy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Content-Security-Policy"] = self._policy
                headers["X-Frame-Options"] = "DENY"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        await self._app(scope, receive, with_headers if scope["type"] == "http" else send)
