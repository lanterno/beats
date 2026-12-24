"""Write lifepete.com's pages beside the app into the built site: the imprint, and the
sitemap that search engines read.

    IMPRINT_NAME=… IMPRINT_ADDRESS=… python3 scripts/gen_pages.py ui/dist/spa

Only the `deploy` job of `.github/workflows/ui.yml` runs it, after the build. What lies in
`ui/public/` is built into everybody's own copy, and a copy must not carry our imprint.

The name and the address are repository secrets, so they are in no commit, and nothing here
prints them: the job's log is public. The address has a line for each line of the letter.
The page itself is public, which is what it is for; search engines are asked to leave it out
of their lists, so it stays out of the sitemap too.
"""

import html
import os
import sys
from pathlib import Path

from site_page import BRAND, NAME, page

SITE = "https://lifepete.com"

# What a search engine should list. The app's other addresses are behind a sign-in.
# `build:month` in ui/ writes the month sheet, in the two languages it speaks.
LISTED = ["/", "/privacy.html", "/month.html", "/monat.html"]


def imprint(name: str, address: str) -> str:
    lines = [name, *address.splitlines()]
    who = "<br>\n".join(html.escape(line.strip()) for line in lines if line.strip())
    email = html.escape(BRAND["contact_email"])
    product = html.escape(NAME)
    body = f"""<h1>Imprint</h1>
<p>{product} (lifepete.com) is run by:</p>
<address>
{who}
</address>
<p>Email: <a href="mailto:{email}">{email}</a></p>
<h2 lang="de">Impressum</h2>
<p lang="de">Betreiber von {product} (lifepete.com) und verantwortlich für den Inhalt ist die oben
genannte Person, erreichbar unter der Adresse und der E-Mail-Adresse dort.</p>
"""
    return page(
        title="Imprint",
        meta='<meta name="robots" content="noindex">',
        origin="Written by scripts/gen_pages.py as the site is deployed.",
        body=body,
    )


def sitemap() -> str:
    urls = "".join(f"  <url><loc>{SITE}{path}</loc></url>\n" for path in LISTED)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n"
    )


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit("usage: gen_pages.py <the built site>")
    site = Path(sys.argv[1])
    if not (site / "index.html").exists():
        sys.exit(f"{site} holds no built site")
    name = os.environ.get("IMPRINT_NAME", "").strip()
    address = os.environ.get("IMPRINT_ADDRESS", "").strip()
    if not name or not address:
        sys.exit("IMPRINT_NAME and IMPRINT_ADDRESS must be set, as repository secrets")

    for listed in LISTED[1:]:
        if not (site / listed.removeprefix("/")).exists():
            sys.exit(f"the site has no {listed}, which the sitemap would name")

    (site / "imprint.html").write_text(imprint(name, address))
    (site / "sitemap.xml").write_text(sitemap())
    robots = site / "robots.txt"
    robots.write_text(f"{robots.read_text().rstrip()}\n\nSitemap: {SITE}/sitemap.xml\n")
    print("wrote imprint.html and sitemap.xml, and named the sitemap in robots.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
