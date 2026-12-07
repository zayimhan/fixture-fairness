"""`python -m app.server [--port 8000] [--no-browser]`: serve the API and the built web
client, and open it in the browser (the one command of the live demo)."""

from __future__ import annotations

import argparse
import threading
import webbrowser

import uvicorn

from .main import WEB_DIST, create_app


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.server", description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser")
    a = ap.parse_args(argv)
    url = f"http://{a.host}:{a.port}/"
    if not (WEB_DIST / "index.html").exists():
        print("Web client not built yet: cd app/web && npm ci && npm run build")
    print(f"fixture-fairness at {url} (Ctrl+C to stop)")
    if not a.no_browser:
        threading.Timer(1.0, webbrowser.open, (url,)).start()
    uvicorn.run(create_app(), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
