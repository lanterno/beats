"""Write the public API's OpenAPI document, and refuse one that breaks a script.

Usage: BEATS_ENV_FILE=.env.test uv run python scripts/dump_public_api.py <path> [--notice-given]

lifepete.com serves the document at /docs/api.json, and `scripts/gen_docs.py` writes the
reference from it. The committed copy is also what the API has promised
(docs/public-api.md): a route, a parameter and a field may be added to it, and none may go
or change its type. Before writing, the new document is held against the old one, so taking
something away fails here, in pre-push and in CI, and says what a script would miss.
`--notice-given` writes it all the same, for the day the year's notice is over.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fastapi import FastAPI

from beats.api.routers.public_api import (
    CALLS_PER_MINUTE,
    CALLS_PER_MINUTE_PER_ACCOUNT,
    router,
)
from beats.brand import APP_NAME

SERVER = "https://api.lifepete.com"
SAID = {"title", "description", "summary", "examples", "deprecated"}
"""What a schema says to a reader. None of it is a promise."""
KNOWN = "x-known-values"
ERROR = {
    "type": "object",
    "description": "What every refusal says.",
    "required": ["detail", "code"],
    "properties": {
        "detail": {"type": "string", "description": "For a person to read."},
        "code": {"type": "string", "description": "For a script to go by."},
        "fields": {
            "type": "array",
            "description": "With VALIDATION_ERROR, each parameter that could not be read.",
            "items": {
                "type": "object",
                "required": ["path", "message"],
                "properties": {"path": {"type": "string"}, "message": {"type": "string"}},
            },
        },
    },
}


def document() -> dict:
    app = FastAPI(
        title=f"{APP_NAME} API",
        version="1",
        description="Reads a person's own hours with a key they made. New fields, and new words "
        "in a field that says one of a few, can appear at any time: ignore what you don't know.",
        servers=[{"url": SERVER}],
        generate_unique_id_function=lambda route: route.name,
    )
    app.include_router(router)
    # `Public` tells these models from the app's own, which no reader sees.
    named = re.sub(r'"(#/components/schemas/)?Public(\w+)"', r'"\1\2"', json.dumps(app.openapi()))
    spec = json.loads(named)
    schemas = spec["components"]["schemas"]
    # FastAPI's own shape of a 422, which this API doesn't answer with.
    for name in ("HTTPValidationError", "ValidationError"):
        schemas.pop(name, None)
    for operation in _operations(spec).values():
        operation["responses"].pop("422", None)
        operation.pop("tags", None)
        # A docstring's line breaks are the code's.
        operation["description"] = " ".join(operation["description"].split())
        operation["responses"]["default"] = {
            "description": "A refusal.",
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
        }
    for model in schemas.values():
        _open_words(model)
    schemas["Error"] = ERROR
    spec["components"]["securitySchemes"] = {"key": {"type": "http", "scheme": "bearer"}}
    spec["security"] = [{"key": []}]
    spec["x-calls-per-minute"] = {
        "key": CALLS_PER_MINUTE,
        "account": CALLS_PER_MINUTE_PER_ACCOUNT,
    }
    return spec


def _open_words(schema: object) -> None:
    """Every field of an answer that says one of a few words, as text with the
    words known today: a client made from a closed list would refuse the whole
    answer on the day there is another."""
    if isinstance(schema, dict):
        if "enum" in schema:
            schema[KNOWN] = schema.pop("enum")
        for value in schema.values():
            _open_words(value)
    elif isinstance(schema, list):
        for value in schema:
            _open_words(value)


def _operations(spec: dict) -> dict[str, dict]:
    return {
        f"{method.upper()} {path}": operation
        for path, methods in spec["paths"].items()
        for method, operation in methods.items()
    }


# ── What a script would miss ─────────────────────────────────────────


def broken(before: dict, after: dict) -> list[str]:
    """What `before` promised and `after` does not keep, a line each."""
    now = _operations(after)
    lines = []
    for name, was in _operations(before).items():
        if name not in now:
            lines.append(f"{name} is gone")
            continue
        lines += [f"{name}: {line}" for line in _parameters(was, now[name], before, after)]
        old, new = _answer(was), _answer(now[name])
        if old.keys() != new.keys():
            lines.append(f"{name}: it answers with {', '.join(new)}, not {', '.join(old)}")
        for kind in old.keys() & new.keys():
            was_said, said = old[kind].get("schema", {}), new[kind].get("schema", {})
            lines += [f"{name}: {line}" for line in _kept("", was_said, said, before, after)]
            columns = old[kind].get("x-columns", [])
            if new[kind].get("x-columns", [])[: len(columns)] != columns:
                lines.append(f"{name}: a column is gone, or no longer where it was")
    return lines


def _answer(operation: dict) -> dict[str, dict]:
    return operation["responses"]["200"].get("content", {})


def _parameters(was: dict, now: dict, before: dict, after: dict) -> Iterator[str]:
    old = {one["name"]: one for one in was.get("parameters", [])}
    new = {one["name"]: one for one in now.get("parameters", [])}
    for name, one in old.items():
        if name not in new:
            yield f"the parameter {name} is gone"
            continue
        yield from _kept(name, one["schema"], new[name]["schema"], before, after)
        # Whoever leaves it out gets another answer, which no type shows.
        if one["schema"].get("default") != new[name]["schema"].get("default"):
            yield f"{name} has another default"
    for name, one in new.items():
        if one["required"] and not old.get(name, {}).get("required"):
            yield f"the parameter {name} is required now"


def _resolved(schema: dict, spec: dict) -> dict:
    if "$ref" not in schema:
        return schema
    return spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]


def _kept(at: str, was: dict, now: dict, before: dict, after: dict) -> Iterator[str]:
    """Whether a value of the new schema can be read, or sent, as one of the
    old. By what the models are made of, never by their names."""
    was, now = _resolved(was, before), _resolved(now, after)
    here = at or "the answer"
    for name, one in was.get("properties", {}).items():
        field = f"{at}.{name}" if at else name
        if name not in now.get("properties", {}):
            yield f"{field} is gone"
        else:
            yield from _kept(field, one, now["properties"][name], before, after)
    if missing := set(was.get("required", [])) - set(now.get("required", [])):
        yield f"{here} may come without {', '.join(sorted(missing))}"
    if "items" in was and "items" in now:
        yield from _kept(f"{at}[]", was["items"], now["items"], before, after)
    if "anyOf" in was and len(was["anyOf"]) == len(now.get("anyOf", [])):
        for old, new in zip(was["anyOf"], now["anyOf"], strict=True):
            yield from _kept(at, old, new, before, after)
    elif "anyOf" in was or "anyOf" in now:
        yield f"{here} has another type"
    if not set(was.get(KNOWN, [])) <= set(now.get(KNOWN, [])):
        yield f"{here} has lost one of its values"
    least, most = -math.inf, math.inf
    if was.get("minimum", least) < now.get("minimum", least) or (
        was.get("maximum", most) > now.get("maximum", most)
    ):
        yield f"{here} takes less than it did"
    # A parameter's default is its caller's to compare; an answer has none.
    looked_at = {"properties", "required", "items", "anyOf", KNOWN, "minimum", "maximum"}
    looked_at |= {"default"} | SAID
    if {k: v for k, v in was.items() if k not in looked_at} != {
        k: v for k, v in now.items() if k not in looked_at
    }:
        yield f"{here} has another type"


def main(argv: list[str]) -> int:
    paths = [one for one in argv[1:] if not one.startswith("--")]
    if len(paths) != 1 or set(argv[1:]) - {*paths, "--notice-given"}:
        print("usage: dump_public_api.py <path> [--notice-given]", file=sys.stderr)
        return 2
    out, spec = Path(paths[0]), document()
    if out.exists() and "--notice-given" not in argv:
        lines = broken(json.loads(out.read_text()), spec)
        if lines:
            print("Scripts that use the public API would break:", file=sys.stderr)
            print("\n".join(f"  {line}" for line in lines), file=sys.stderr)
            print("It was promised a year's notice first (docs/public-api.md).", file=sys.stderr)
            return 1
    out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
