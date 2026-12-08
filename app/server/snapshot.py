"""Write the API response of one plan as JSON for the web client's unit tests (step 11b
used it for the static Plan screen): `python -m app.server.snapshot` →
app/web/src/data/plan-2025-26-d2-5.json (2025-26, D2 draw 5 with C1 days, the live-demo
draw)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from .main import create_app

OUT = Path(__file__).resolve().parents[1] / "web" / "src" / "data" / "plan-2025-26-d2-5.json"


def main() -> int:
    c = TestClient(create_app(web_dist=None))
    season = c.get("/api/season/examples/2025-26").json()["season"]
    r = c.post("/api/plan", json={"season": season, "design": "D2", "seed": 5})
    r.raise_for_status()
    data = r.json()
    for s in data["solve"]["steps"]:  # machine-dependent, keep the file stable
        s["seconds"] = 0.0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
