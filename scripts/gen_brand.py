#!/usr/bin/env python3
"""Stamp the product name from `shared/brand.json` into every surface that shows it.

The same file names the AI assistant (the coach, to the code: Pete, to people)
and the contact address; those go only into the three code constants. The
assistant's name is its own value, so either name can change without the other.

The name people see is needed by the SPA, the API and the companion, and the
companion alone carries it in eight native files — Info.plists, the Android
manifest, the Windows and Linux runners, its web shell — none of which can
import code. Each surface keeps one constant its own code reads (`brand.ts`,
`brand.py`, `brand.dart`); this script writes the same value into those and into
the native files, so changing the name is one edit here plus one run.

Build identifiers are deliberately not targets: bundle IDs, package and binary
names, `beats_companion.app`. They are not shown as a name, and changing them
changes the installed app's identity.

Run with --check to fail when a target is stale, which is what CI and the
pre-push hook do. A target whose pattern no longer matches exactly once is an
error either way: it means the file moved on and the stamp would silently miss.

--check also reads the code trees for either name written out by hand,
which the stamp cannot catch and so used to accumulate (#376 found five in
one companion screen). A literal is not stale, it is simply not the constant,
and a rename would leave it saying the old name in the middle of the new one.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "shared" / "brand.json"

# The name lands inside Dart, TS, Python, C, XML, JSON and .rc string literals.
# Keeping it to characters none of them escape is simpler than escaping for each.
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .-]*")

# The contact address: where a person writes to reach the operator, the one
# PRIVACY.md gives for deletion. The API words refusals around it (a suspended
# account's notice names it), so it is brand data the same way the name is.
SAFE_EMAIL = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")

# (file, text before the name, text after it). Both are regexes; the name
# between them is whatever is there now, so a rename rewrites the old value.
TARGETS: list[tuple[str, str, str]] = [
    ("ui/client/shared/config/brand.ts", r'export const APP_NAME = "', r'";'),
    ("backoffice/client/shared/config/brand.ts", r'export const APP_NAME = "', r'";'),
    ("browser-extension/src/brand.ts", r'export const APP_NAME = "', r'";'),
    ("api/src/beats/brand.py", r'APP_NAME = "', r'"'),
    ("companion/lib/brand.dart", r"const String appName = '", r"';"),
    ("companion/macos/Runner/Info.plist", r"<key>CFBundleName</key>\s*<string>", r"</string>"),
    (
        "companion/macos/Runner/Info.plist",
        r"<key>CFBundleDisplayName</key>\s*<string>",
        r"</string>",
    ),
    ("companion/ios/Runner/Info.plist", r"<key>CFBundleName</key>\s*<string>", r"</string>"),
    (
        "companion/ios/Runner/Info.plist",
        r"<key>CFBundleDisplayName</key>\s*<string>",
        r"</string>",
    ),
    ("companion/android/app/src/main/AndroidManifest.xml", r'android:label="', r'"'),
    ("companion/web/manifest.json", r'"name": "', r'"'),
    ("companion/web/manifest.json", r'"short_name": "', r'"'),
    ("companion/web/index.html", r'"apple-mobile-web-app-title" content="', r'"'),
    ("companion/web/index.html", r"<title>", r"</title>"),
    ("companion/windows/runner/main.cpp", r'window\.Create\(L"', r'"'),
    ("companion/windows/runner/Runner.rc", r'"FileDescription", "', r'"'),
    ("companion/windows/runner/Runner.rc", r'"ProductName", "', r'"'),
    ("companion/linux/runner/my_application.cc", r'gtk_header_bar_set_title\(header_bar, "', r'"'),
    ("companion/linux/runner/my_application.cc", r'gtk_window_set_title\(window, "', r'"'),
]

# The assistant's name: the coach as people meet it. Only the three code
# constants carry it; no native file shows it.
ASSISTANT_TARGETS: list[tuple[str, str, str]] = [
    ("ui/client/shared/config/brand.ts", r'export const ASSISTANT_NAME = "', r'";'),
    ("api/src/beats/brand.py", r'ASSISTANT_NAME = "', r'"'),
    ("companion/lib/brand.dart", r"const String assistantName = '", r"';"),
]

# The contact address lives only in the three code constants; no native file
# shows it.
EMAIL_TARGETS: list[tuple[str, str, str]] = [
    ("ui/client/shared/config/brand.ts", r'export const CONTACT_EMAIL = "', r'";'),
    ("api/src/beats/brand.py", r'CONTACT_EMAIL = "', r'"'),
    ("companion/lib/brand.dart", r"const String contactEmail = '", r"';"),
]


# The code that may name the product: the constants the stamp writes, which
# every other file reads through. A name in any other file under these trees
# is a literal, whatever it is spelled in.
CODE_TREES = ("ui/client", "api/src", "companion/lib", "backoffice/client", "browser-extension/src")
CODE_SUFFIXES = (".ts", ".tsx", ".py", ".dart")
NAMING_FILES = {
    "ui/client/shared/config/brand.ts",
    "backoffice/client/shared/config/brand.ts",
    "browser-extension/src/brand.ts",
    "api/src/beats/brand.py",
    "companion/lib/brand.dart",
}
# A comment may say the name — it is prose about the product, not text anyone
# reads in the app. Crude but on the right side of the mistake: a false
# negative here is a literal that stays, a false positive is a failing check
# nobody can satisfy. A Python docstring is prose the same way, and so is a
# JSX comment.
COMMENT = re.compile(r"\s*(//|///|#|\*|/\*|\{/\*)")
# A string literal on one line: double-quoted, backticked, or single-quoted
# where the quote does not follow a letter (so "reply's" opens nothing).
STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|`[^`\n]*`|(?<![A-Za-z])\'(?:[^\'\\\n]|\\.)*\'')
# Text between two JSX tags on one line.
JSX_TEXT = re.compile(r">([^<>{}]+)<")


def _shown(line: str) -> list[str]:
    """The parts of a line a person could read: its string literals and its
    JSX text."""
    return [m.group(0) for m in STRING.finditer(line)] + JSX_TEXT.findall(line)


def literals(name: re.Pattern[str], strings_only: bool = False) -> list[str]:
    """Where the name is written out instead of read from the constant.

    With `strings_only`, only inside a string literal or JSX text: the
    assistant's name is also the mascot's component and class, which is code
    naming him, not text anyone reads."""
    found = []
    for tree in CODE_TREES:
        for path in sorted((ROOT / tree).rglob("*")):
            if path.suffix not in CODE_SUFFIXES or not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel in NAMING_FILES:
                continue
            in_docstring = False
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if path.suffix == ".py" and line.count('"""') % 2 == 1:
                    in_docstring = not in_docstring
                    continue
                if in_docstring or COMMENT.match(line) or '"""' in line:
                    continue
                parts = _shown(line) if strings_only else [line]
                if any(name.search(part) for part in parts):
                    found.append(f"{rel}:{number}: {line.strip()}")
    return found


def load_brand() -> tuple[str, str, str]:
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    names = (data["name"], data["assistant_name"])
    for key, name in zip(("name", "assistant_name"), names, strict=True):
        if not SAFE_NAME.fullmatch(name):
            raise SystemExit(
                f"{SOURCE.relative_to(ROOT)}: {key} {name!r} must be letters, digits, spaces, "
                "dots or hyphens"
            )
    email = data["contact_email"]
    if not SAFE_EMAIL.fullmatch(email):
        raise SystemExit(f"{SOURCE.relative_to(ROOT)}: contact_email {email!r} is not an address")
    return names[0], names[1], email


def stamp(text: str, before: str, after: str, name: str, where: str) -> str:
    pattern = re.compile(f"({before})[^\"'<\\n]*({after})")
    stamped, count = pattern.subn(lambda m: m.group(1) + name + m.group(2), text)
    if count != 1:
        raise SystemExit(f"{where}: expected one match for {before!r}, found {count}")
    return stamped


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if a target is out of date")
    args = parser.parse_args()

    name, assistant, email = load_brand()
    files: dict[str, str] = {}
    for value, targets in (
        (name, TARGETS),
        (assistant, ASSISTANT_TARGETS),
        (email, EMAIL_TARGETS),
    ):
        for rel, before, after in targets:
            if rel not in files:
                files[rel] = (ROOT / rel).read_text(encoding="utf-8")
            files[rel] = stamp(files[rel], before, after, value, rel)

    stale: list[str] = []
    for rel, updated in files.items():
        path = ROOT / rel
        if updated == path.read_text(encoding="utf-8"):
            continue
        if args.check:
            stale.append(rel)
        else:
            path.write_text(updated, encoding="utf-8")
            print(f"stamped {rel}")

    if stale:
        print(
            "shared/brand.json is out of date in:\n  "
            + "\n  ".join(stale)
            + "\nRun: python3 scripts/gen_brand.py",
            file=sys.stderr,
        )
        return 1
    if args.check:
        # The product name anywhere in a line. The assistant's only as a word
        # (Pete sits inside LifePete), and only where people would read it: in
        # a string literal or a JSX text node. Pete is also the mascot's
        # component and class, and docstrings may talk about him; neither is
        # text anyone reads in the app, so a triple-quoted docstring is not a
        # literal here either.
        word = re.compile(rf"\b{re.escape(assistant)}\b")
        checks = (
            ("product name", re.compile(re.escape(name)), False),
            ("assistant's name", word, True),
        )
        for label, pattern, strings_only in checks:
            written_out = literals(pattern, strings_only=strings_only)
            if written_out:
                print(
                    f"the {label} is written out rather than read from the constant:\n  "
                    + "\n  ".join(written_out)
                    + "\nRead it from brand.ts / brand.py / brand.dart instead.",
                    file=sys.stderr,
                )
                return 1
        print(
            f"product name {name!r} and assistant {assistant!r} are current in {len(files)} "
            "files, and written out nowhere"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
