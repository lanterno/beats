"""Write lifepete.com's pages beside the app into the built site: the imprint, the articles in
`site/`, and the sitemap that search engines read.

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

from site_page import BRAND, NAME, ROOT, page

SITE = "https://lifepete.com"

# What a search engine should list. The app's other addresses are behind a sign-in.
# `build:month` in ui/ writes the month sheet, in the two languages it speaks.
LISTED = ["/", "/privacy.html", "/month.html", "/monat.html"]

# (file in `site/`, title, what a search engine shows). The file is the page's body, in which
# `{name}` is the product's. The figures in the overtime article are the app's own: they are
# what `running_balance` in api/src/beats/domain/contracts.py answers for that week.
ARTICLES = [
    (
        "overtime-balance",
        "How an overtime balance is counted",
        "What a working day owes on 80%, what a public holiday, a sick day or half a day off "
        "changes, and why your count and your employer's differ. With a week worked out.",
    ),
]

ARTICLE_STYLE = """<style>
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: right; padding: .45rem 0 .45rem .8rem; border-bottom: 1px solid var(--wash); }
th:first-child, td:first-child { text-align: left; padding-left: 0; }
</style>"""


def listed() -> list[str]:
    return LISTED + [f"/{file}.html" for file, _, _ in ARTICLES]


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


def article(file: str, title: str, description: str) -> str:
    said = html.escape(description)
    return page(
        title=title,
        meta=f'<meta name="description" content="{said}">\n'
        f'<link rel="canonical" href="{SITE}/{file}.html">\n{ARTICLE_STYLE}',
        origin=f"Written by scripts/gen_pages.py from site/{file}.html. Edit that.",
        body=(ROOT / "site" / f"{file}.html").read_text().replace("{name}", html.escape(NAME)),
    )


def sitemap() -> str:
    urls = "".join(f"  <url><loc>{SITE}{path}</loc></url>\n" for path in listed())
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

    for file, title, description in ARTICLES:
        (site / f"{file}.html").write_text(article(file, title, description))
    for path in listed()[1:]:
        if not (site / path.removeprefix("/")).exists():
            sys.exit(f"the site has no {path}, which the sitemap would name")

    (site / "imprint.html").write_text(imprint(name, address))
    (site / "sitemap.xml").write_text(sitemap())
    robots = site / "robots.txt"
    robots.write_text(f"{robots.read_text().rstrip()}\n\nSitemap: {SITE}/sitemap.xml\n")
    print("wrote imprint.html, the articles and sitemap.xml, and named the sitemap in robots.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
