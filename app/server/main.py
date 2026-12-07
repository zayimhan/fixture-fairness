"""App factory: the API routers under /api and the built web client at / (if built)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse

from . import errors
from .routers import plan, real, reschedule, season

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"
TITLE = "fixture-fairness"
VERSION = "0.1.0"

NOT_BUILT = """<!doctype html><html lang="tr"><meta charset="utf-8">
<title>fixture-fairness</title>
<p>Arayüz henüz derlenmedi. Bir kez çalıştırın:</p>
<pre>cd app/web
npm ci
npm run build</pre>
<p>Sonra <code>python -m app.server</code> komutunu yeniden başlatın.
API belgeleri: <a href="/docs">/docs</a></p></html>"""


def create_app(web_dist: Path | None = WEB_DIST) -> FastAPI:
    """The FastAPI app. `web_dist` = folder of the built client (None: API only)."""
    app = FastAPI(
        title=TITLE,
        version=VERSION,
        description="Fair first-half fixtures: draw, match days, reschedule (docs/MODEL.md).",
    )
    errors.install(app)
    for module in (season, plan, reschedule, real):
        app.include_router(module.router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    _serve_web(app, web_dist)
    return app


def _serve_web(app: FastAPI, dist: Path | None) -> None:
    """Static files of the built client; every other non-API path gets index.html, so the
    client-side routes (/plan, /takvim, ...) work on reload."""
    index = None if dist is None else dist / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        if index is None or not index.exists():
            return HTMLResponse(NOT_BUILT)
        if path.startswith("api/"):
            return HTMLResponse("not found", status_code=404)
        file = (dist / path).resolve()
        if path and file.is_file() and file.is_relative_to(dist.resolve()):
            return FileResponse(file)
        return FileResponse(index)
