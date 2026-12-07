"""Write the OpenAPI schema to `app/web/openapi.json` (input of the TypeScript types).

    python -m app.server.openapi          # write
    python -m app.server.openapi --check  # exit 1 if the file is stale

A test runs the check, and `npm run check:types` fails if the generated TypeScript types
differ from this file, so the client never uses stale types.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .main import create_app

PATH = Path(__file__).resolve().parents[1] / "web" / "openapi.json"


def schema_text() -> str:
    schema = create_app(web_dist=None).openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    text = schema_text()
    if "--check" in argv:
        current = PATH.read_text(encoding="utf-8") if PATH.exists() else ""
        if current != text:
            print(f"{PATH} is stale: run python -m app.server.openapi")
            return 1
        print("openapi.json is up to date")
        return 0
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
