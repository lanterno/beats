"""Markdown as a page beside the app shows it, for `gen_privacy.py` and `gen_docs.py`:
headings with GitHub's anchors, and links that lead somewhere. Not a script of its own.
"""

import re
import sys
from collections.abc import Callable

from markdown_it import MarkdownIt
from markdown_it.token import Token


def anchor(heading: str) -> str:
    """As GitHub makes it, so a link within the text works in both places."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def render(text: str, *, source: str, link: Callable[[str], str]) -> tuple[str, list[tuple[str, str]]]:
    """The text as HTML, and its second-level headings as (anchor, words). `link` turns an
    address that is neither a place on the page nor a whole one into where it leads; a link
    to a heading that is not there stops the script."""
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(text)
    anchors: set[str] = set()
    sections: list[tuple[str, str]] = []
    for at, token in enumerate(tokens):
        if token.type == "heading_open":
            words = "".join(t.content for t in tokens[at + 1].children or [])
            name = anchor(words)
            anchors.add(name)
            token.attrSet("id", name)
            if token.tag == "h2":
                sections.append((name, words))

    def links(tokens: list[Token]):
        for token in tokens:
            if token.type == "link_open":
                yield token
            yield from links(token.children or [])

    for token in links(tokens):
        href = str(token.attrGet("href"))
        if href.startswith("#"):
            if href[1:] not in anchors:
                sys.exit(f"{source} links to {href}, and no heading is that")
        elif not re.match(r"https?://|mailto:", href):
            token.attrSet("href", link(href))
    return md.renderer.render(tokens, md.options, {}), sections
