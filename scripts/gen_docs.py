# /// script
# requires-python = ">=3.12"
# dependencies = ["markdown-it-py==4.0.0"]
# ///
"""Render lifepete.com's documentation, `site/docs/*.md`, into the pages beside it.

The words are Markdown. The lists of the MCP server's tools, resources and prompts are
written from `site/docs/mcp.json`, which the server's own code gives, so neither can say
what the other does not. After a change to either:

    (cd api && BEATS_ENV_FILE=.env.test uv run python scripts/dump_mcp.py ../site/docs/mcp.json)
    uv run scripts/gen_docs.py

Run with --check to fail when a page is stale, as CI and pre-push do. The pages are
committed, since the deploy job, which holds secrets, installs nothing: `gen_pages.py` copies
them into the built site. They are not in `ui/public/`, which goes into everybody's own copy.
"""

import html
import json
import re
import sys
from pathlib import Path

from site_markdown import render
from site_page import BRAND, NAME, page

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "site" / "docs"

# (file, title, what a search engine shows). The navigation has them in this order.
PAGES = [
    ("index", "Documentation", f"How to connect an AI assistant to {NAME}, and its MCP server."),
    (
        "connect-an-assistant",
        "Connect an assistant",
        f"Let Claude or another AI assistant read your hours in {NAME}, and run your timer if you "
        "let it.",
    ),
    (
        "mcp",
        "MCP server",
        f"Reference of {NAME}'s MCP server: address, signing in, and every tool, resource and "
        "prompt.",
    ),
]

STYLE = """main { max-width: 72rem; }
.top { display: flex; flex-wrap: wrap; gap: .25rem 1.25rem; align-items: baseline; padding-bottom: .9rem; border-bottom: 1px solid var(--wash); }
.top a { text-decoration: none; padding: .35rem 0; }
.top a:hover { text-decoration: underline; }
.top a:first-child { font-weight: 700; font-size: 1.15rem; color: inherit; margin-right: .5rem; }
.top a[aria-current] { color: inherit; box-shadow: 0 2px var(--link); }
:focus-visible { outline: 3px solid var(--link); outline-offset: 2px; border-radius: .2rem; }
.text { max-width: 46rem; min-width: 0; }
.text > h1:first-child { margin-top: 1.5rem; }
.contents ul { list-style: none; margin: 0; padding: 0; }
.contents li { margin: 0; }
.contents a { display: block; padding: .28rem 0; text-decoration: none; font-size: .92rem; line-height: 1.35; }
.contents a:hover { text-decoration: underline; }
.contents li li a { padding-left: .8rem; font-family: ui-monospace, monospace; font-size: .82rem; }
.contents summary { cursor: pointer; font-weight: 700; padding: .5rem 0; }
@media (min-width: 64rem) {
  .columns { display: grid; grid-template-columns: 15rem minmax(0, 1fr); gap: 3rem; }
  .contents { position: sticky; top: 0; align-self: start; max-height: 100vh; overflow-y: auto; padding: 1.6rem .5rem 1.5rem 0; }
}
@supports selector(::details-content) {
  @media (min-width: 64rem) {
    .contents summary { display: none; }
    .contents details::details-content { content-visibility: visible; }
  }
}
h3 { margin: 2.2rem 0 .4rem; line-height: 1.3; }
h2, h3 { scroll-margin-top: 1rem; }
.table { overflow-x: auto; margin: 1rem 0; }
table { border-collapse: collapse; width: 100%; font-size: .92rem; }
th, td { text-align: left; vertical-align: top; padding: .5rem .9rem .5rem 0; border-bottom: 1px solid var(--wash); overflow-wrap: normal; }
th { font-size: .82rem; }
td code { overflow-wrap: anywhere; }
pre { background: var(--wash); border-radius: .7rem; padding: .9rem 1.1rem; overflow-x: auto; line-height: 1.5; }
pre code { background: none; padding: 0; font-size: .85rem; }
.tool { border-top: 1px solid var(--wash); padding-top: .2rem; margin-top: 2.2rem; }
.tool h3 { margin-top: 1.2rem; }
.tool h3 code { font-size: 1.05rem; }
.tool .called { font-weight: 400; margin-left: .4rem; }
.tool p { margin: .5rem 0; }
h4 { margin: 1.3rem 0 .2rem; font-size: .92rem; }
details > summary { cursor: pointer; padding: .4rem 0; color: var(--link); }
.listed { margin: .3rem 0; font-size: .92rem; }
.listed > div { padding: .5rem 0; border-bottom: 1px solid var(--wash); }
.listed dt span { font-size: .85rem; margin-left: .3rem; }
.listed dd { margin: .15rem 0 0; }
.listed code { overflow-wrap: anywhere; }
@media (min-width: 48rem) {
  td:first-child code { white-space: nowrap; }
  .listed > div { display: grid; grid-template-columns: 15rem minmax(0, 1fr); gap: 1rem; }
  .listed dt span { display: block; margin: .15rem 0 0; }
  .listed dd { margin: 0; }
}
"""


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def words(text: str) -> str:
    """A sentence of the server's, with the names of its tools and fields set as code."""
    return re.sub(
        r"`([^`]+)`|\b([a-z]+(?:_[a-z]+)+)\b", lambda m: f"<code>{m[1] or m[2]}</code>", esc(text)
    )


def listed(rows: list[tuple[str, str, str]]) -> str:
    """Names, each with what it is and what it says: a list and not a table, which a phone
    has no room for."""
    items = "".join(
        f"<div><dt><code>{esc(name)}</code> <span>{what}</span></dt><dd>{said}</dd></div>\n"
        for name, what, said in rows
    )
    return f'<dl class="listed">\n{items}</dl>\n'


def kind(schema: dict) -> str:
    """What a value is, in a few words: "text or null", "list of Session"."""
    if "$ref" in schema:
        return esc(schema["$ref"].rsplit("/", 1)[1])
    if "anyOf" in schema:
        return " or ".join(kind(one) for one in schema["anyOf"])
    if "enum" in schema:
        return " or ".join(f"<code>{esc(json.dumps(v))}</code>" for v in schema["enum"])
    if "const" in schema:
        return f"<code>{esc(json.dumps(schema['const']))}</code>"
    match schema.get("type"):
        case "array":
            return f"list of {kind(schema.get('items', {}))}"
        case "string":
            return {"date": "date", "date-time": "date and time"}.get(schema.get("format"), "text")
        case "integer":
            return "whole number"
        case "number":
            return "number"
        case "boolean":
            return "true or false"
        case "null":
            return "null"
        case "object":
            return "object"
        case other:
            sys.exit(f"mcp.json has a kind of value this script does not know: {other}, {schema}")


def limits(schema: dict) -> str:
    said = []
    low, high = schema.get("minimum"), schema.get("maximum")
    if low is not None and high is not None:
        said.append(f"{low:g} to {high:g}")
    if "multipleOf" in schema:
        said.append(f"in steps of {schema['multipleOf']:g}")
    if "maxLength" in schema:
        said.append(f"at most {schema['maxLength']:,} characters")
    if "maxItems" in schema:
        least = schema.get("minItems")
        said.append(f"{least} to {schema['maxItems']}" if least else f"at most {schema['maxItems']}")
    if "maxLength" in schema.get("items", {}):
        said.append(f"each at most {schema['items']['maxLength']:,} characters")
    return f" ({', '.join(said)})" if said else ""


def arguments(schema: dict) -> str:
    rows = []

    def add(within: str, properties: dict, required: list[str]) -> None:
        for name, one in properties.items():
            must = ", <b>required</b>" if name in required else ""
            rows.append(
                (within + name, kind(one) + limits(one) + must, words(one.get("description", "")))
            )
            inner = one.get("items", {})
            add(f"{name}[].", inner.get("properties", {}), inner.get("required", []))

    add("", schema.get("properties", {}), schema.get("required", []))
    return f"<h4>Arguments</h4>\n{listed(rows)}" if rows else "<p>It takes no arguments.</p>\n"


def fields(properties: dict) -> str:
    return listed(
        [(name, kind(one), words(one.get("description", ""))) for name, one in properties.items()]
    )


def answer(schema: dict) -> str:
    parts = [fields(schema["properties"])]
    for name, one in schema.get("$defs", {}).items():
        about = f"<p>{words(one['description'])}</p>\n" if one.get("description") else ""
        body = fields(one["properties"]) if "properties" in one else f"<p>{kind(one)}</p>\n"
        parts.append(f"<h4>{esc(name)}</h4>\n{about}{body}")
    return f"<details><summary>What it answers with</summary>\n{''.join(parts)}</details>\n"


def tools(reference: dict) -> str:
    parts = []
    for tool in reference["tools"]:
        marks = [] if tool["scope"] == "read" else [f"Needs <code>{tool['scope']}</code>"]
        if tool["needs_every_project"]:
            marks.append("Needs every project")
        said = f'<p class="marks"><b>{". ".join(marks)}.</b></p>\n' if marks else ""
        parts.append(
            f'<section class="tool">\n<h3 id="{tool["name"]}"><code>{tool["name"]}</code> '
            f'<span class="called">{esc(tool["title"])}</span></h3>\n{said}'
            f"<p>{words(tool['description'])}</p>\n{arguments(tool['input_schema'])}"
            f"{answer(tool['output_schema'])}</section>\n"
        )
    return "".join(parts)


def resources(reference: dict) -> str:
    return listed(
        [
            (r["uri"], f"{esc(r['title'])}, <code>{r['mime_type']}</code>", words(r["description"]))
            for r in reference["resources"]
        ]
    )


def prompts(reference: dict) -> str:
    return "".join(
        f'<h3 id="{p["name"]}"><code>{p["name"]}</code></h3>\n<p>{esc(p["description"])}</p>\n'
        f'<details><summary>What it asks</summary>\n'
        + "".join(f"<p>{words(part)}</p>\n" for part in p["text"].split("\n\n"))
        + "</details>\n"
        for p in reference["prompts"]
    )


def contents(sections: list[tuple[str, str]], reference: dict | None) -> str:
    items = []
    for name, said in sections:
        inner = ""
        if reference and name == "tools":
            inner = "".join(
                f'<li><a href="#{t["name"]}">{t["name"]}</a></li>' for t in reference["tools"]
            )
            inner = f"<ul>{inner}</ul>"
        items.append(f'<li><a href="#{name}">{esc(said)}</a>{inner}</li>\n')
    return f"<ul>\n{''.join(items)}</ul>\n"


def rendered(name: str, title: str, description: str) -> str:
    text = (DOCS / f"{name}.md").read_text().replace("[[contact]]", BRAND["contact_email"])
    reference = json.loads((DOCS / "mcp.json").read_text()) if name == "mcp" else None
    if reference:
        for key, rate in reference["calls_per_minute"].items():
            text = text.replace(f"[[calls_{key}]]", rate.split("/")[0])

    def link(href: str) -> str:
        file = href.partition("#")[0]
        if file not in {f"{other}.html" for other, _, _ in PAGES}:
            sys.exit(f"{name}.md links to {href}, which is no page")
        return href

    body, sections = render(text, source=f"{name}.md", link=link)
    if reference:
        for key, write in (("tools", tools), ("resources", resources), ("prompts", prompts)):
            body = body.replace(f"<p>[[{key}]]</p>\n", write(reference))
    if left := re.search(r"\[\[\w+\]\]", body):
        sys.exit(f"{name}.md has a {left[0]} that nothing fills")
    # A table with nothing in its head has none: Markdown knows no table without one.
    body = re.sub(r"<thead>\s*<tr>\s*(<th></th>\s*)+</tr>\s*</thead>\s*", "", body)
    body = body.replace("<table>", '<div class="table"><table>')
    body = body.replace("</table>", "</table></div>")
    # Wider than a phone, so it scrolls: reachable by keyboard then.
    body = body.replace("<pre>", '<pre tabindex="0">')

    here = "".join(
        f'<a href="{other}.html"{" aria-current=\"page\"" if other == name else ""}>{esc(called)}</a>\n'
        for other, called, _ in PAGES
    )
    top = f'<nav class="top" aria-label="Documentation">\n<a href="/">{esc(NAME)}</a>\n{here}</nav>'
    if len(sections) > 2:
        body = (
            '<div class="columns">\n<nav class="contents" aria-label="On this page">\n'
            f"<details><summary>On this page</summary>\n{contents(sections, reference)}</details>\n"
            f'</nav>\n<div class="text">\n{body}</div>\n</div>\n'
        )
    else:
        body = f'<div class="text">\n{body}</div>\n'
    return page(
        title=title,
        meta=f'<meta name="description" content="{html.escape(description)}">',
        origin=f"Written by scripts/gen_docs.py from site/docs/{name}.md. Edit that.",
        body=body,
        style=STYLE,
        top=top,
    )


def main() -> int:
    stale = []
    for name, title, description in PAGES:
        file = DOCS / f"{name}.html"
        now = rendered(name, title, description)
        if "--check" not in sys.argv[1:]:
            file.write_text(now)
            print(f"wrote {file.relative_to(ROOT)} ({len(now):,} characters)")
        elif not file.exists() or file.read_text() != now:
            stale.append(str(file.relative_to(ROOT)))
    if stale:
        print(f"stale: {', '.join(stale)}. Run: uv run scripts/gen_docs.py", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
