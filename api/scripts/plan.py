"""The marketing and sales plan, from this computer to its private bucket.

Usage: uv run python scripts/plan.py pull|check|push <path to plan.json>

`pull` fetches the version the back office shows, `check` says which rules the
file breaks (docs/backoffice.md § The plan), and `push` checks it and replaces
the version that was pulled, and no other: one written since is refused, and
has to be pulled first. `check` and `push` hold the bets to the pulled version,
which is kept beside the file as `.plan-pulled.json`.

It goes through `gcloud storage`, with the sign-in of whoever runs it. The plan
is private and this repository is not, so it works in no checkout that has a
remote. The bucket is `<project>-plans` (terraform/plans.tf), or
`OPERATOR_PLANS_BUCKET`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from beats.operator.plan import OBJECT, Plan, PlanUnreadable, parse, problems, today_utc

PULLED = ".plan-pulled.json"
REPOSITORY = Path(__file__).resolve().parents[2]


def fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def _gcloud(*args: str) -> str:
    done = _run("gcloud", *args)
    if done.returncode != 0:
        raise SystemExit(fail(done.stderr.strip()))
    return done.stdout


def _url() -> str:
    bucket = os.environ.get("OPERATOR_PLANS_BUCKET")
    if not bucket:
        bucket = f"{_gcloud('config', 'get-value', 'project').strip()}-plans"
    return f"gs://{bucket}/{OBJECT}"


def _generation(url: str) -> int:
    """The live version's, or 0 where nothing was ever written."""
    done = _run("gcloud", "storage", "objects", "describe", url, "--format=value(generation)")
    if done.returncode == 0:
        return int(done.stdout.strip())
    if "404" in done.stderr or "not found" in done.stderr.lower():
        return 0
    raise SystemExit(fail(done.stderr.strip()))


def _is_published(folder: Path) -> bool:
    """Whether what is written here could be pushed to somewhere."""
    return bool(_run("git", "-C", str(folder), "remote").stdout.strip())


def _keep(folder: Path, generation: int, text: str | None) -> None:
    kept = {"generation": generation, "text": text}
    (folder / PULLED).write_text(json.dumps(kept), "utf-8")


def _kept(folder: Path) -> tuple[int, Plan | None] | None:
    path = folder / PULLED
    if not path.exists():
        return None
    kept = json.loads(path.read_text("utf-8"))
    return kept["generation"], parse(kept["text"]) if kept["text"] else None


def pull(path: Path) -> int:
    url = _url()
    generation = _generation(url)
    if generation == 0:
        _keep(path.parent, 0, None)
        print("No plan was ever written. The next push writes the first.")
        return 0
    text = _gcloud("storage", "cat", f"{url}#{generation}")
    kept = _kept(path.parent)
    if path.exists() and path.read_text("utf-8") != text:
        if kept is None or kept[0] != generation:
            return fail(f"{path} differs from the live plan. Move it away, then pull.")
        print(f"{path} has changes of yours, and the live plan has not moved. Left as it is.")
        return 0
    path.write_text(text, "utf-8")
    _keep(path.parent, generation, text)
    print(f"Pulled version {generation}.")
    return 0


def check(path: Path) -> int:
    try:
        plan = parse(path.read_text("utf-8"))
    except PlanUnreadable as e:
        return fail(str(e))
    kept = _kept(path.parent)
    broken = problems(plan, today=today_utc(), before=kept[1] if kept else None)
    broken += [
        f"words.{said.id}: no {said.proof} in the repository"
        for said in plan.words
        if said.proof and not (REPOSITORY / said.proof).exists()
    ]
    if broken:
        return fail("\n".join(broken))
    waiting = [step for step in plan.steps if step.waits_for_owner]
    minutes = sum(step.minutes or 0 for step in waiting)
    print(f"A good plan: {len(waiting)} waiting for the owner, {minutes} minutes.")
    return 0


def push(path: Path) -> int:
    if (refused := check(path)) != 0:
        return refused
    kept = _kept(path.parent)
    if kept is None:
        return fail("Pull first: a push replaces the version that was pulled, and no other.")
    url = _url()
    done = _run(
        "gcloud",
        "storage",
        "cp",
        str(path),
        url,
        f"--if-generation-match={kept[0]}",
        "--content-type=application/json",
        "--cache-control=no-store",
    )
    if done.returncode != 0:
        if "412" in done.stderr or "precondition" in done.stderr.lower():
            return fail("The live plan is newer than the one you pulled. Pull it first.")
        return fail(done.stderr.strip())
    generation = _generation(url)
    _keep(path.parent, generation, path.read_text("utf-8"))
    print(f"Pushed version {generation}. The back office shows it now.")
    return 0


def main(argv: list[str]) -> int:
    commands = {"pull": pull, "check": check, "push": push}
    if len(argv) != 3 or argv[1] not in commands:
        print(f"usage: plan.py {'|'.join(commands)} <path to plan.json>", file=sys.stderr)
        return 2
    path = Path(argv[2]).expanduser().resolve()
    if not path.parent.is_dir():
        return fail(f"No folder {path.parent}.")
    if _is_published(path.parent):
        return fail(f"{path.parent} is in a checkout with a remote. The plan is private.")
    return commands[argv[1]](path)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
