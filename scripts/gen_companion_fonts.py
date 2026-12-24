#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools>=4.50,<5"]
# ///
"""Cut the companion's two typefaces down to the scripts it can expect.

The app used to fetch M PLUS Rounded 1c and Zen Maru Gothic from Google Fonts the
first time it opened, which told Google the device's address and drew that first
screen in another face. They come with it instead. Whole they are nearly 4 MB a
weight, almost all of it Japanese, so each keeps what lies below U+2C00: Latin,
Greek, Cyrillic, punctuation, arrows and signs. Flutter falls back per character,
so a name in any other script is drawn by the system, as on the web
(`ui/client/fonts.css`).

Nothing else changes: names, line metrics and features stay.

Run it with `uv run scripts/gen_companion_fonts.py`, which brings fontTools, and
commit what it wrote. The sources are pinned to a google/fonts commit and each
file's hash, so a run writes the same bytes. `gen_latin_dash.py` cuts the small
face that stands in front of Zen Maru.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from io import BytesIO
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "companion" / "assets" / "fonts"
SOURCE = (
    "https://raw.githubusercontent.com/google/fonts/"
    "84efd8ad78c3710ad14bd909e3bc407151885628/ofl/{folder}/{file}"
)
SHA256 = {
    "mplusrounded1c/MPLUSRounded1c-Regular.ttf": (
        "b75708b53e45b06d17d470aeeca5b766e3d1b3999f03f13ec4eb863ca846c14c"
    ),
    "mplusrounded1c/MPLUSRounded1c-Medium.ttf": (
        "adfde1b6bae58719c4e0144612a94232e72fc5ca655c4722165fe88d06521a70"
    ),
    "mplusrounded1c/MPLUSRounded1c-Bold.ttf": (
        "c358630584e8e2d8fbd6121d0f4693255ffef6d1e6d4f3441fd6e5a963a11f9e"
    ),
    "mplusrounded1c/MPLUSRounded1c-ExtraBold.ttf": (
        "8e7c15901dca87f1451b356dda594f7d092ba252a5dcc47da74523a242493c36"
    ),
    "zenmarugothic/ZenMaruGothic-Regular.ttf": (
        "a0c0b53543e0993ae2225e629c833f3d51495ad31720694ff112ce4ce11111ef"
    ),
    "zenmarugothic/ZenMaruGothic-Medium.ttf": (
        "3cfdb98a13571ede17fcc769f5093a97c38b80a7b9b2ab754a26b4d822092b3b"
    ),
    "zenmarugothic/ZenMaruGothic-Bold.ttf": (
        "fe24426b9c8b5523a0146a8235c8674eccf0493af354a53ec895c3596d9eb745"
    ),
}
KEPT = range(0x0000, 0x2C00)


def fetch(name: str) -> bytes:
    folder, file = name.split("/")
    url = SOURCE.format(folder=folder, file=file)
    with urllib.request.urlopen(url) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SHA256[name]:
        sys.exit(f"{url}\n  sha256 {digest}, expected {SHA256[name]}")
    return data


def cut(data: bytes) -> TTFont:
    font = TTFont(BytesIO(data), recalcTimestamp=False)
    options = subset.Options()
    # Copyright, licence and names travel with every copy.
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.layout_features = ["*"]
    # Features reach glyphs of their own, but none of the kanji they were for.
    options.layout_closure = False
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=KEPT)
    subsetter.subset(font)
    return font


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in SHA256:
        path = OUT / name.split("/")[1]
        cut(fetch(name)).save(path)
        print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
