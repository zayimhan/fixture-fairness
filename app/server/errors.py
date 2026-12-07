"""Every invalid input becomes 422 with `ErrorOut` (issues with path, message, hint), so
the UI can show each problem next to its field (ARCHITECTURE §2, rule 6)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from fixture_opt import api

from .convert import issues_out
from .models import ErrorOut, IssueOut

UNPROCESSABLE = 422
ERROR_RESPONSES = {UNPROCESSABLE: {"model": ErrorOut, "description": "invalid input"}}


def _path(loc: tuple) -> str:
    """('body', 'season', 'teams', 3, 'name') -> 'season.teams[3].name'."""
    out = ""
    for part in loc[1:] if loc and loc[0] == "body" else loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def install(app: FastAPI) -> None:
    @app.exception_handler(api.InputError)
    async def input_error(_: Request, exc: api.InputError) -> JSONResponse:
        body = ErrorOut(issues=issues_out(exc.issues))
        return JSONResponse(body.model_dump(mode="json"), status_code=UNPROCESSABLE)

    @app.exception_handler(RequestValidationError)
    async def request_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [
            IssueOut(path=_path(tuple(e.get("loc", ()))), severity="error", message=e["msg"])
            for e in exc.errors()
        ]
        return JSONResponse(
            ErrorOut(issues=issues).model_dump(mode="json"), status_code=UNPROCESSABLE
        )
