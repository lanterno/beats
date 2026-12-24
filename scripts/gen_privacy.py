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
import sys
from pathlib import Path

from site_markdown import render
from site_page import NAME, page

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "PRIVACY.md"
PAGE = ROOT / "ui" / "public" / "privacy.html"
REPOSITORY = "https://github.com/lanterno/beats/blob/main/"


def rendered() -> str:
    body, _ = render(
        SOURCE.read_text(),
        source=SOURCE.name,
        link=lambda href: REPOSITORY + href.removeprefix("./"),
    )
    return page(
        title="Privacy",
        meta=f'<meta name="description" content="What {html.escape(NAME)} does with your data.">',
        origin="Written by scripts/gen_privacy.py from PRIVACY.md. Edit that.",
        body=body,
    )


def main() -> int:
    current = rendered()
    if "--check" not in sys.argv[1:]:
        PAGE.write_text(current)
        print(f"wrote {PAGE.relative_to(ROOT)}")
        return 0
    if PAGE.exists() and PAGE.read_text() == current:
        return 0
    print("ui/public/privacy.html is stale: uv run scripts/gen_privacy.py", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
