"""Look at LifePete as a stranger would, from outside: the released files and the live site.

    python3 scripts/shop_window.py            the release GitHub calls Latest
    python3 scripts/shop_window.py v0.9.1     that one, which must fail

Tests watch the code; this watches what people are handed, which can break with every test
green. `.github/workflows/shop-window.yml` runs it every day, beside a run of the images and
a visit in a browser. It says everything it found before it fails, and it writes nothing.

Each run downloads one Linux daemon, so one of those downloads a day is ours.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

REPOSITORY = "lanterno/beats"
SITE = "https://lifepete.com"
ARCHIVE = "beatsd-linux-amd64.tar.gz"
# The pages beside the home page (ui/client/pages/homepage/besidePages.ts).
BESIDE = ("/hobbies.html", "/overtime.html", "/freelance.html", "/teams.html")
TITLE = re.compile(rb"<title>[^<]*")

problems: list[str] = []


def check(ok: bool, what: str, otherwise: str = "") -> bool:
    print(f"{'ok  ' if ok else 'FAIL'} {what}{'' if ok or not otherwise else ': ' + otherwise}")
    if not ok:
        problems.append(what)
    return ok


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def get(url: str, *, follow: bool = True):
    """The answer's status, headers and bytes. A refusal is an answer; no answer raises."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; shop-window-check)"}
    if url.startswith("https://api.github.com/") and (token := os.environ.get("GITHUB_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    opener = urllib.request.build_opener(*([] if follow else [Stay]))
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=60) as answer:
            return answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as refusal:
        return refusal.code, refusal.headers, refusal.read()


def github(path: str):
    status, _, body = get(f"https://api.github.com/repos/{REPOSITORY}/{path}")
    if status != 200:
        raise RuntimeError(f"GitHub answered {status} for {path}")
    return json.loads(body)


def version(text: str) -> tuple[int, ...]:
    """The highest version a text names; an advisory may name several."""
    return max(
        (tuple(map(int, found)) for found in re.findall(r"(\d+)\.(\d+)\.(\d+)", text)),
        default=(),
    )


def latest(asked: str | None) -> str:
    """The release under test. The others carry tags of their own (companion-v…)."""
    tag = asked or github("releases/latest")["tag_name"]
    if not check(re.fullmatch(r"v\d+\.\d+\.\d+", tag) is not None, f"Latest is a v* tag ({tag})"):
        return tag
    newest = max(
        (
            release["tag_name"]
            for release in github("releases?per_page=100")
            if re.fullmatch(r"v\d+\.\d+\.\d+", release["tag_name"])
            and not release["draft"]
            and not release["prerelease"]
        ),
        key=version,
    )
    check(tag == newest, "Latest is the newest v* release", f"{newest} is newer than {tag}")
    return tag


def advisories(tag: str) -> None:
    """Whoever downloads Latest gets every fix we have told the world to get."""
    for advisory in github("security-advisories?state=published&per_page=100"):
        for hole in advisory["vulnerabilities"]:
            fixed = version(hole["patched_versions"] or "")
            what = f"Latest has the fix of {advisory['ghsa_id']}"
            check(bool(fixed) and version(tag) >= fixed, what, hole["patched_versions"] or "none")


def daemon(tag: str) -> None:
    base = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{ARCHIVE}"
    status, _, archive = get(base)
    if not check(status == 200, "the daemon downloads", str(status)):
        return
    _, _, listed = get(f"{base}.sha256")
    digest = hashlib.sha256(archive).hexdigest()
    if not check(digest in listed.decode(), "the daemon is the file its checksum names"):
        return
    with tempfile.TemporaryDirectory() as home:
        with tarfile.open(fileobj=BytesIO(archive)) as tar:
            tar.extractall(home, filter="data")
        binary = next((p for p in Path(home).rglob("beatsd*") if p.is_file()), None)
        if not check(binary is not None, "the archive holds the daemon"):
            return

        def says(*args: str) -> str:
            # A home of its own: what a computer that never had one is told.
            env = {"HOME": home, "PATH": os.environ["PATH"]}
            ran = subprocess.run(
                [str(binary), *args], env=env, capture_output=True, text=True, timeout=60
            )
            return ran.stdout if ran.returncode == 0 else f"exit {ran.returncode}: {ran.stderr}"

        said = says("version")
        check(tag.removeprefix("v") in said, "the daemon runs and says its version", said.strip())
        said = says("config", "--json")
        check(
            re.search(r'"https://api\.lifepete\.com/?"', said) is not None,
            "the daemon talks to lifepete.com",
            said.strip(),
        )


def www() -> None:
    try:
        status, headers, _ = get(f"https://www.{SITE[8:]}/privacy.html?a=1", follow=False)
        answer = f"{status} {headers.get('Location')}"
    except OSError as error:
        answer = str(error)
    wanted = [f"{code} {SITE}/privacy.html?a=1" for code in (301, 308)]
    check(answer in wanted, "www leads to the same page without it", answer)


def picture() -> None:
    _, _, page = get(f"{SITE}/")
    named = re.search(rb'property="og:image" content="([^"]+)"', page)
    if not check(named is not None, "the home page names a preview picture"):
        return
    status, headers, image = get(named[1].decode())
    kind = headers.get("Content-Type", "")
    real = image.startswith((b"\xff\xd8\xff", b"\x89PNG"))
    check(
        status == 200 and kind.startswith("image/") and real, "it is a picture", f"{status} {kind}"
    )


def pages() -> None:
    _, _, body = get(f"{SITE}/sitemap.xml")
    try:
        listed = [loc.text or "" for loc in ET.fromstring(body).iter() if loc.tag.endswith("}loc")]
    except ET.ParseError as error:
        listed = []
        check(False, "the sitemap is XML", str(error))
    else:
        check(f"{SITE}/" in listed, "the sitemap is XML and lists the home page")
    for url in [*listed, f"{SITE}/imprint.html"]:
        status, _, page = get(url)
        check(status == 200 and TITLE.search(page) is not None, f"{url} is there", str(status))

    # What a search engine or an assistant reads, which runs no script.
    home = get(f"{SITE}/")[2]
    check(b"<h1" in home, "the home page says what it says without a script")
    # Cloudflare hides an address unless the page marks it (docs/pricing.md, *The beta*).
    check(b'href="mailto:' in home, "the home page gives the address to write to without a script")
    for path in ("/month.html", "/monat.html", *BESIDE):
        check(b"<h1" in get(f"{SITE}{path}")[2], f"{path} says what it says without a script")
    for path in BESIDE:
        # They are built without one, and Cloudflare adds one where it hides an address.
        loads = re.search(rb"<script[^>]*\ssrc=", get(f"{SITE}{path}")[2])
        check(loads is None, f"{path} loads no script")
    for path, wanted in (("/sign-in", 200), ("/project/any", 200), ("/no-such-page", 404)):
        status, _, _ = get(f"{SITE}{path}")
        check(status == wanted, f"{path} answers {wanted}", str(status))


def main() -> int:
    tag = ""

    def release() -> None:
        nonlocal tag
        tag = latest(sys.argv[1] if len(sys.argv) > 1 else None)

    for look in (
        release,
        lambda: advisories(tag),
        lambda: daemon(tag),
        www,
        picture,
        pages,
    ):
        try:
            look()
        except Exception as error:  # noqa: BLE001 - the rest is still worth looking at
            check(False, "a look came to an end", repr(error))
    if problems:
        print(f"\n{len(problems)} of these a stranger would meet.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
