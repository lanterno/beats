"""The frame of lifepete.com's pages beside the app: `gen_privacy.py`, `gen_docs.py` and
`gen_pages.py` fill it. A page is a file, with no script and no font from anywhere else, so reading it
tells nobody anything, and it opens whatever state the app is in.
"""

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = json.loads((ROOT / "shared" / "brand.json").read_text())
NAME = BRAND["name"]

# The app's afternoon and dusk panels (ui/client/global.css), by the device's setting.
# `email_off` keeps Cloudflare, in front of lifepete.com, from hiding the address to write
# to behind a script of its own.
TEMPLATE = """<!doctype html>
<html lang="en">
<!-- {origin} -->
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · {name}</title>
{meta}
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
{style}</style>
</head>
<body>
<main>
{top}
<!--email_off-->
{body}<!--/email_off-->
</main>
</body>
</html>
"""


def page(
    *, title: str, meta: str, origin: str, body: str, style: str = "", top: str | None = None
) -> str:
    """`title` is text; `meta`, `origin` (a comment's words), `body` and `top`, the way back
    above it, are HTML already. `style` is CSS added to the frame's."""
    name = html.escape(NAME)
    return TEMPLATE.format(
        name=name,
        title=html.escape(title),
        meta=meta,
        origin=origin,
        body=body,
        style=style,
        top=f'<p><a href="/">{name}</a></p>' if top is None else top,
    )
