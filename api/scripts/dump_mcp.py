"""Dump what the MCP server offers to a JSON file, for its reference on lifepete.com.

Usage: BEATS_ENV_FILE=.env.test uv run python scripts/dump_mcp.py <output_path>

The tools, resources and prompts as an assistant is given them, from the registry the
server itself reads, so the page cannot say what the server does not (`scripts/gen_docs.py`
renders it). No database is asked. Everything is in the order the code has it, the same at
every run, so drift shows as a plain `git diff --exit-code`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from beats.api.mcp_server import MCP_CALLS_PER_MINUTE, MCP_CALLS_PER_MINUTE_PER_ACCOUNT
from beats.coach.assistant_prompts import PROMPTS
from beats.coach.resources import RESOURCES
from beats.coach.tools import TOOLS


def reference() -> dict:
    return {
        "calls_per_minute": {
            "token": MCP_CALLS_PER_MINUTE,
            "account": MCP_CALLS_PER_MINUTE_PER_ACCOUNT,
        },
        "tools": [
            {
                "name": tool.name,
                "title": tool.title,
                "description": tool.description,
                "scope": tool.scope,
                # Not offered to an assistant limited to some projects.
                "needs_every_project": not tool.by_project,
                "input_schema": tool.input_schema,
                "output_schema": tool.output_schema,
            }
            for tool in TOOLS
            if "mcp" in tool.doors
        ],
        "resources": [
            {
                "uri": one.uri,
                "title": one.title,
                "description": " ".join(filter(None, [one.description, one.parts])),
                "mime_type": one.mime_type,
            }
            for one in RESOURCES
        ],
        "prompts": [
            {"name": one.name, "title": one.title, "description": one.description, "text": one.text}
            for one in PROMPTS
        ],
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: dump_mcp.py <output_path>", file=sys.stderr)
        return 2
    out = Path(argv[1])
    out.write_text(json.dumps(reference(), indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
