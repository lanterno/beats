#!/usr/bin/env python3
"""Draw Pete, the assistant's mascot, into every surface that shows him.

Pete is an anime alarm clock grown from the logo (roadmaps/pete.md, *The
character*): the day ring as his rim, its gold arc ending in the sun dot, a
cream face that carries the mood, alarm bells for buns, an ahoge, stubby arms
and two feet. He is drawn here, in code, rather than by hand in an editor, so
that a change to his eyes is made once and lands in every mood and both crops.

For each mood this writes two SVGs into `shared/brand/pete/`:

- `pete-<mood>.svg`    the whole figure, with what the mood adds around him
                       (sparkles, thought bubbles, z's, a sweat drop);
- `avatar-<mood>.svg`  the head alone on a square, for a speaker mark or an
                       icon; it reads down to 20 px.

and copies them to the web app (`ui/public/pete/`) and the companion
(`companion/assets/pete/`). Every figure has a cream sticker outline so the
navy parts read on the dusk sky as well as the afternoon one. The outline is
drawn as shapes, not an SVG filter: the companion renders through
`flutter_svg`, which does not do filters.

Run with --check to fail when an output is stale, as CI and pre-push do.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "shared" / "brand" / "pete"
COPIES = [ROOT / "ui" / "public" / "pete", ROOT / "companion" / "assets" / "pete"]

# The logo's colours (shared/brand/mark.svg), the face's cream and the blush.
NAVY = "#1A2446"
TRACK = "#2E3E6E"
GOLD = "#F5C35E"
CREAM = "#FFF8E8"
SHINE = "#FFF1C9"
BLUSH = "#F2917E"
IRIS = "#3E63B0"
IRIS_LIGHT = "#79A9E8"
MARKS = "#D9CDB0"
SWEAT = "#9FD0F0"
TONGUE = "#F07A6A"

# The sticker outline's width beyond each shape's own edge, in viewBox units.
OUTLINE = 7

MOODS = ("happy", "thinking", "joy", "worried", "sleepy")

# The body's centre and the rim's outer radius; everything is placed from them.
CX, CY, R = 100, 122, 64
# How far round the rim the gold arc runs, in degrees clockwise from twelve:
# the logo's, from twelve to eight.
ARC = 240


def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def polar(r: float, deg: float) -> tuple[float, float]:
    """A point at radius `r` from the body's centre, `deg` clockwise from twelve."""
    a = math.radians(deg)
    return CX + r * math.sin(a), CY - r * math.cos(a)


def bell(cx: float, cy: float, deg: float) -> str:
    return (
        f'<g transform="rotate({_f(deg)} {_f(cx)} {_f(cy)})">'
        f'<path d="M{_f(cx - 20)} {_f(cy + 8)} A20 22 0 0 1 {_f(cx + 20)} {_f(cy + 8)} Z" '
        f'fill="{GOLD}" stroke="{NAVY}" stroke-width="4" stroke-linejoin="round"/>'
        f'<path d="M{_f(cx - 11)} {_f(cy - 2)} A12 13 0 0 1 {_f(cx - 2)} {_f(cy - 11)}" '
        f'fill="none" stroke="{SHINE}" stroke-width="3.5" stroke-linecap="round"/>'
        f'<circle cx="{_f(cx)}" cy="{_f(cy - 15)}" r="4" fill="{GOLD}" '
        f'stroke="{NAVY}" stroke-width="3"/>'
        "</g>"
    )


def arm(x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{NAVY}" stroke-width="9" '
        'stroke-linecap="round"/>'
        f'<circle cx="{x2}" cy="{y2}" r="7.5" fill="{CREAM}" stroke="{NAVY}" stroke-width="3.5"/>'
    )


def arms(mood: str) -> str:
    left = arm(42, 132, 24, 150)
    right = arm(158, 132, 176, 150)
    if mood == "joy":
        return arm(42, 110, 22, 78) + arm(158, 110, 178, 78)
    if mood == "thinking":
        return arm(42, 132, 26, 150) + arm(156, 116, 176, 98)
    if mood == "worried":
        return arm(42, 132, 24, 148) + arm(158, 132, 176, 148)
    return left + right


def feet() -> str:
    return "".join(
        f'<ellipse cx="{100 + dx}" cy="190" rx="13" ry="8" '
        f'transform="rotate({rot} {100 + dx} 190)" fill="{NAVY}"/>'
        for dx, rot in ((-30, -18), (30, 18))
    )


def ahoge() -> str:
    return (
        f'<path d="M100 52 C 97 38, 108 30, 118 28 C 126 27, 128 36, 121 38" '
        f'fill="none" stroke="{NAVY}" stroke-width="4.5" stroke-linecap="round"/>'
    )


def bells() -> str:
    lx, ly = polar(74, -38)
    rx, ry = polar(74, 38)
    return bell(lx, ly, -38) + bell(rx, ry, 38)


def rim() -> str:
    """The day ring: navy, its track, the gold arc and the sun dot."""
    r = R - 6
    ex, ey = polar(r, ARC)
    large = 1 if ARC > 180 else 0
    return (
        f'<circle cx="{CX}" cy="{CY}" r="{R}" fill="{NAVY}"/>'
        f'<circle cx="{CX}" cy="{CY}" r="{r}" fill="none" stroke="{TRACK}" stroke-width="6"/>'
        f'<path d="M{CX} {CY - r} A{r} {r} 0 {large} 1 {_f(ex)} {_f(ey)}" fill="none" '
        f'stroke="{GOLD}" stroke-width="6" stroke-linecap="round"/>'
        f'<circle cx="{_f(ex)}" cy="{_f(ey)}" r="7" fill="{GOLD}" stroke="{NAVY}" stroke-width="2"/>'
    )


def dial() -> str:
    """The cream face and its twelve hour marks."""
    out = [f'<circle cx="{CX}" cy="{CY}" r="{R - 12}" fill="{CREAM}"/>']
    for h in range(12):
        x, y = polar(R - 18, h * 30)
        out.append(
            f'<circle cx="{_f(x)}" cy="{_f(y)}" r="{2.2 if h % 3 == 0 else 1.4}" fill="{MARKS}"/>'
        )
    return "".join(out)


# The face. Eyes sit at (EL, EY) and (ER, EY).
EL, ER, EY = 79, 121, 123


def eye(x: float, y: float, side: int, look: tuple[float, float] = (0, 0), small=False) -> str:
    """An open anime eye. `side` is +1 for the right eye, -1 for the left: the
    lash flicks outward."""
    lx, ly = look
    o = side
    return (
        f'<ellipse cx="{x}" cy="{y}" rx="10.5" ry="14.5" fill="{NAVY}"/>'
        f'<ellipse cx="{x + lx}" cy="{y + 4 + ly}" rx="7.5" ry="8.5" fill="{IRIS}"/>'
        f'<ellipse cx="{x + lx}" cy="{y + 7.5 + ly}" rx="5" ry="4" fill="{IRIS_LIGHT}"/>'
        f'<circle cx="{x - 3.5 + lx}" cy="{y - 4.5 + ly}" r="{3 if small else 4.6}" fill="#fff"/>'
        f'<circle cx="{x + 4 + lx}" cy="{y + 5 + ly}" r="1.9" fill="#fff"/>'
        f'<path d="M{x - 10 * o} {y - 10} Q{x} {y - 20} {x + 10 * o} {y - 10} '
        f'L{x + 14 * o} {y - 13.5}" fill="none" stroke="{NAVY}" stroke-width="3.8" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def eyes_open(look=(0, 0), small=False) -> str:
    return eye(EL, EY, -1, look, small) + eye(ER, EY, 1, look, small)


def eyes_arc(up: bool) -> str:
    """Closed eyes: ^ ^ when `up`, a sleeper's curves when not."""
    out = []
    for x in (EL, ER):
        if up:
            d = f"M{x - 10} {EY + 3} Q{x} {EY - 10} {x + 10} {EY + 3}"
        else:
            d = f"M{x - 10} {EY} Q{x} {EY + 8} {x + 10} {EY}"
        out.append(
            f'<path d="{d}" fill="none" stroke="{NAVY}" stroke-width="4" stroke-linecap="round"/>'
        )
    return "".join(out)


def blush() -> str:
    return "".join(
        f'<ellipse cx="{x}" cy="137" rx="8" ry="4.2" fill="{BLUSH}" opacity="0.55"/>'
        for x in (70, 130)
    )


def mouth(d: str) -> str:
    return f'<path d="{d}" fill="none" stroke="{NAVY}" stroke-width="3" stroke-linecap="round"/>'


def face(mood: str) -> str:
    if mood == "happy":
        return eyes_open() + blush() + mouth("M93 140 Q100 147 107 140")
    if mood == "thinking":
        return eyes_open(look=(3, -4)) + blush() + mouth("M97 144 Q103 146 107 141")
    if mood == "joy":
        return (
            eyes_arc(up=True)
            + blush()
            + f'<path d="M91 136 Q100 136 109 136 Q108 150 100 150 Q92 150 91 136 Z" fill="{NAVY}"/>'
            + f'<path d="M95 146 Q100 142 105 146 Q103 150 100 150 Q97 150 95 146 Z" '
            f'fill="{TONGUE}"/>'
        )
    if mood == "worried":
        brows = "".join(
            f'<path d="M{x - 9} {EY - 19 + d} L{x + 9} {EY - 19 - d}" stroke="{NAVY}" '
            'stroke-width="3.5" stroke-linecap="round"/>'
            for x, d in ((EL, 4), (ER, -4))
        )
        return eyes_open(small=True) + brows + blush() + mouth("M92 143 Q96 139 100 143 Q104 147 108 143")
    if mood == "sleepy":
        return eyes_arc(up=False) + blush() + f'<ellipse cx="100" cy="142" rx="3.5" ry="4" fill="{NAVY}"/>'
    raise ValueError(mood)


def sparkle(x: float, y: float, s: float) -> str:
    return (
        f'<path d="M{x} {y - s} Q{x} {y} {x + s} {y} Q{x} {y} {x} {y + s} '
        f'Q{x} {y} {x - s} {y} Q{x} {y} {x} {y - s} Z" fill="{GOLD}" '
        f'stroke="{NAVY}" stroke-width="2" stroke-linejoin="round"/>'
    )


def extras(mood: str) -> str:
    """What a mood adds around the figure."""
    if mood == "joy":
        return sparkle(18, 52, 9) + sparkle(184, 46, 7) + sparkle(170, 22, 5)
    if mood == "thinking":
        return "".join(
            f'<circle cx="{150 + i * 12}" cy="{40 - i * 6}" r="{3 + i}" fill="#fff" '
            f'stroke="{NAVY}" stroke-width="2.5"/>'
            for i in range(3)
        )
    if mood == "sleepy":
        return (
            f'<path d="M156 56 h11 l-11 12 h11 M174 36 h8 l-8 9 h8" fill="none" '
            f'stroke="{NAVY}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if mood == "worried":
        return (
            f'<path d="M160 92 Q166 104 160 108 Q154 104 160 92 Z" fill="{SWEAT}" '
            f'stroke="{NAVY}" stroke-width="2" stroke-linejoin="round"/>'
        )
    return ""


_SHAPE = re.compile(r"<(path|circle|ellipse)\b([^>]*?)/>")


def outline(markup: str) -> str:
    """The same shapes in cream, each grown by OUTLINE on every side: drawn
    behind the figure, they are its sticker edge."""

    def grow(m: re.Match[str]) -> str:
        tag, attrs = m.group(1), m.group(2)
        width = re.search(r'stroke-width="([\d.]+)"', attrs)
        stroked = 'stroke="' in attrs
        w = (float(width.group(1)) if width and stroked else 0) + 2 * OUTLINE
        attrs = re.sub(r'\s(fill|stroke|stroke-width|opacity|stroke-linejoin)="[^"]*"', "", attrs)
        filled = 'fill="none"' not in m.group(2)
        fill = CREAM if filled else "none"
        return (
            f'<{tag}{attrs} fill="{fill}" stroke="{CREAM}" stroke-width="{_f(w)}" '
            'stroke-linejoin="round"/>'
        )

    return _SHAPE.sub(grow, markup)


def figure(mood: str) -> str:
    silhouette = feet() + bells() + ahoge() + arms(mood) + rim() + extras(mood)
    # Arms and extras sit where the mood puts them; feet, bells and the
    # ahoge behind the rim, so the rim's edge is the body's.
    behind = feet() + bells() + ahoge() + arms(mood)
    body = behind + rim() + dial() + face(mood) + extras(mood)
    return outline(silhouette) + body


def head(mood: str) -> str:
    silhouette = bells() + ahoge() + rim()
    return outline(silhouette) + bells() + ahoge() + rim() + dial() + face(mood)


def svg(view_box: str, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def outputs() -> dict[str, str]:
    out: dict[str, str] = {}
    for mood in MOODS:
        out[f"pete-{mood}.svg"] = svg("-8 -8 216 226", figure(mood), f"Pete, {mood}")
        out[f"avatar-{mood}.svg"] = svg("17 14 166 166", head(mood), f"Pete, {mood}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if any output is stale")
    args = parser.parse_args()

    files = outputs()
    stale = []
    for folder in [SOURCE, *COPIES]:
        for name, text in files.items():
            path = folder / name
            current = path.read_text() if path.exists() else None
            if current == text:
                continue
            if args.check:
                stale.append(path.relative_to(ROOT))
            else:
                folder.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        extra = sorted(
            p for p in folder.glob("*.svg") if p.name not in files
        ) if folder.exists() else []
        for path in extra:
            if args.check:
                stale.append(path.relative_to(ROOT))
            else:
                path.unlink()

    if stale:
        print("Pete's drawings are stale; run scripts/gen_pete.py and commit what it writes:")
        for path in stale:
            print(f"  {path}")
        return 1
    if args.check:
        print(f"Pete's {len(files)} drawings are current in {1 + len(COPIES)} places")
    return 0


if __name__ == "__main__":
    sys.exit(main())
