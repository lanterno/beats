# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py==4.0.0"]
# ///
"""Render PRIVACY.md into the web app's own page, `ui/public/privacy.html`.

Google shows an app's name on its sign-in page only if the app's own domain has the
privacy policy, and a person deciding whether to sign up should not be sent to GitHub for
it. The page is a file, not a route of the app: no script, no font from anywhere else, so
reading it tells nobody anything, and it opens whatever state the app is in.

PRIVACY.md stays the one text. Edit it, then:

    uv run scripts/gen_privacy.py

Run with --check to fail when the page is stale, as CI and pre-push do.
"""

import html
import json
import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "PRIVACY.md"
PAGE = ROOT / "ui" / "public" / "privacy.html"
REPOSITORY = "https://github.com/lanterno/beats/blob/main/"
NAME = json.loads((ROOT / "shared" / "brand.json").read_text())["name"]

# The app's afternoon and dusk panels (ui/client/global.css), by the device's setting.
# `email_off` keeps Cloudflare, in front of lifepete.com, from hiding the address to write
# to behind a script of its own.
TEMPLATE = """<!doctype html>
<html lang="en">
<!-- Written by scripts/gen_privacy.py from PRIVACY.md. Edit that. -->
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Privacy · {name}</title>
<meta name="description" content="What {name} does with your data.">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<style>
:root {{ color-scheme: light dark; --page: hsl(45 56% 96%); --ink: hsl(204 23% 20%); --link: hsl(37 77% 31%); --wash: hsl(203 35% 85%); }}
@media (prefers-color-scheme: dark) {{
  :root {{ --page: hsl(225 41% 21%); --ink: hsl(210 36% 95%); --link: hsl(41 89% 66%); --wash: hsl(225 30% 33%); }}
}}
body {{ margin: 0; background: var(--page); color: var(--ink); font: 1rem/1.65 system-ui, sans-serif; }}
main {{ max-width: 44rem; margin: 0 auto; padding: 2rem 1.25rem 4rem; overflow-wrap: break-word; }}
h1, h2 {{ line-height: 1.25; text-wrap: balance; }}
h2 {{ margin-top: 2.5rem; }}
li {{ margin: .4rem 0; }}
a {{ color: var(--link); }}
code {{ background: var(--wash); border-radius: .3rem; padding: .1em .3em; font-size: .9em; }}
</style>
</head>
<body>
<main>
<p><a href="/">{name}</a></p>
<!--email_off-->
{body}<!--/email_off-->
</main>
</body>
</html>
"""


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
    return TEMPLATE.format(name=html.escape(NAME), body=md.renderer.render(tokens, md.options, {}))


def main() -> int:
    page = render(SOURCE.read_text())
    if "--check" not in sys.argv[1:]:
        PAGE.write_text(page)
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if PAGE.exists() and PAGE.read_text() == page:
        return 0
    print("ui/public/privacy.html is stale: uv run scripts/gen_privacy.py", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
