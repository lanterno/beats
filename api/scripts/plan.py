"""The marketing and sales plan, from this computer to its private bucket.

Usage: uv run python scripts/plan.py pull|check|push <path to plan.json>

`pull` fetches the version the back office shows and prints what the owner
answered on its page, `check` says which rules the file breaks
(docs/backoffice.md § The plan), and `push` checks it and replaces the version
that was pulled, and no other: one written since is refused, and has to be
pulled first, and so has an answer that no `pull` has shown. `check` and `push`
hold the bets to the pulled version, which is kept beside the file as `.plan-pulled.json`.

It goes through `gcloud storage`, with the sign-in of whoever runs it. The plan
is private and this repository is not, so it works in no checkout that has a
remote. The bucket is `<project>-plans` (terraform/plans.tf), or
`OPERATOR_PLANS_BUCKET`; the answers' is `<project>-plan-answers`, or
`OPERATOR_PLAN_ANSWERS_BUCKET`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from beats.operator import plan_answers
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


def _bucket(setting: str, suffix: str) -> str:
    named = os.environ.get(setting)
    return named or f"{_gcloud('config', 'get-value', 'project').strip()}-{suffix}"


def _url() -> str:
    return f"gs://{_bucket('OPERATOR_PLANS_BUCKET', 'plans')}/{OBJECT}"


def _answers() -> tuple[int, plan_answers.Answers]:
    bucket = _bucket("OPERATOR_PLAN_ANSWERS_BUCKET", "plan-answers")
    url = f"gs://{bucket}/{plan_answers.OBJECT}"
    generation = _generation(url)
    if generation == 0:
        return 0, plan_answers.Answers()
    text = _gcloud("storage", "cat", f"{url}#{generation}")
    return generation, plan_answers.Answers.model_validate_json(text)


def _say_answers(plan: Plan, answers: plan_answers.Answers) -> None:
    """What the owner pressed, for the steps that still wait. One given to an
    older wording is said as well: the page asks again, and it was an answer."""
    for step in plan.steps:
        given = answers.given.get(step.id)
        if given is None or not step.waits_for_owner:
            continue
        label = next((a.label for a in step.answers if a.key == given.key), given.key)
        older = "" if given.seen == plan_answers.hash_of(step) else ", to an older wording"
        print(f"{step.id}: {given.key} ({label}), {given.given_at:%Y-%m-%d %H:%M} UTC{older}")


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


def _keep(folder: Path, generation: int, text: str | None, answers: int) -> None:
    kept = {"generation": generation, "text": text, "answers": answers}
    (folder / PULLED).write_text(json.dumps(kept), "utf-8")


def _kept(folder: Path) -> tuple[int, Plan | None, int] | None:
    """The version that was pulled, its plan, and the answers' version then."""
    path = folder / PULLED
    if not path.exists():
        return None
    kept = json.loads(path.read_text("utf-8"))
    plan = parse(kept["text"]) if kept["text"] else None
    return kept["generation"], plan, kept.get("answers", 0)


def pull(path: Path) -> int:
    url = _url()
    generation = _generation(url)
    answered, answers = _answers()
    if generation == 0:
        _keep(path.parent, 0, None, answered)
        print("No plan was ever written. The next push writes the first.")
        return 0
    text = _gcloud("storage", "cat", f"{url}#{generation}")
    kept = _kept(path.parent)
    if path.exists() and path.read_text("utf-8") != text:
        if kept is None or kept[0] != generation:
            return fail(f"{path} differs from the live plan. Move it away, then pull.")
        print(f"{path} has changes of yours, and the live plan has not moved. Left as it is.")
    else:
        path.write_text(text, "utf-8")
        print(f"Pulled version {generation}.")
    _keep(path.parent, generation, text, answered)
    _say_answers(parse(text), answers)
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
    answered, _ = _answers()
    if answered != kept[2]:
        return fail("The owner answered since you pulled. Pull first: your file is left as it is.")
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
    _keep(path.parent, generation, path.read_text("utf-8"), answered)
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
