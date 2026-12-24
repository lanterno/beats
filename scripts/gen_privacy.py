# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py==4.0.0"]
# ///
"""Render PRIVACY.md into the web app's own page, `ui/public/privacy.html`.

Google shows an app's name on its sign-in page only if the app's own domain has the
privacy policy, and a person deciding whether to sign up should not be sent to GitHub for
it. `site_page.py` has the frame around it.

PRIVACY.md stays the one text. Edit it, then:

    uv run scripts/gen_privacy.py

Run with --check to fail when the page is stale, as CI and pre-push do.
"""

import html
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

from site_page import NAME, page

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "PRIVACY.md"
PAGE = ROOT / "ui" / "public" / "privacy.html"
REPOSITORY = "https://github.com/lanterno/beats/blob/main/"


def anchor(heading: str) -> str:
    """As GitHub makes it, so a link within the text works in both places."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def render(text: str) -> str:
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(text)
    anchors: set[str] = set()
    for at, token in enumerate(tokens):
        if token.type == "heading_open":
            inline = tokens[at + 1].children or []
            name = anchor("".join(t.content for t in inline))
            anchors.add(name)
            token.attrSet("id", name)

    def links(tokens: list[Token]):
        for token in tokens:
            if token.type == "link_open":
                yield token
            yield from links(token.children or [])

    for link in links(tokens):
        href = str(link.attrGet("href"))
        if href.startswith("#"):
            if href[1:] not in anchors:
                sys.exit(f"PRIVACY.md links to {href}, and no heading is that")
        elif not re.match(r"https?://|mailto:", href):
            link.attrSet("href", REPOSITORY + href.removeprefix("./"))
    return page(
        title="Privacy",
        meta=f'<meta name="description" content="What {html.escape(NAME)} does with your data.">',
        origin="Written by scripts/gen_privacy.py from PRIVACY.md. Edit that.",
        body=md.renderer.render(tokens, md.options, {}),
    )


def main() -> int:
    rendered = render(SOURCE.read_text())
    if "--check" not in sys.argv[1:]:
        PAGE.write_text(rendered)
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if PAGE.exists() and PAGE.read_text() == rendered:
        return 0
    print("ui/public/privacy.html is stale: uv run scripts/gen_privacy.py", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
