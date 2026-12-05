"""The local web server. It listens only on this computer and answers only the app's own page."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import JSONResponse

from supertutor import api

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _default_origins() -> list[str]:
    configured = os.environ.get("SUPERTUTOR_ALLOWED_ORIGINS", "")
    if configured.strip():
        return [o.strip() for o in configured.split(",") if o.strip()]
    return []  # the app's own page is always allowed; a dev server elsewhere must be named in SUPERTUTOR_ALLOWED_ORIGINS


def _default_webui() -> Path | None:
    # Installed app: next to the code. From source: the pages `npm run build` writes to web/out.
    for candidate in (os.environ.get("SUPERTUTOR_WEBUI"), Path(__file__).parent / "webui", Path(__file__).parents[1] / "web" / "out"):
        if candidate and Path(candidate).is_dir():
            return Path(candidate)
    return None


def create_app(allowed_origins: Iterable[str] | None = None, webui_dir: Path | None = None) -> FastAPI:
    origins = list(allowed_origins) if allowed_origins is not None else _default_origins()
    # Interactive docs and the schema are off: the app is not a public API.
    app = FastAPI(title="Super Tutor", docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        try:
            host = urlsplit(f"//{request.headers.get('host') or ''}").hostname or ""
        except ValueError:  # e.g. "[evil.example]": not an address at all
            host = ""
        if host not in LOCAL_HOSTS:
            return JSONResponse({"detail": {"code": "bad_host", "hint": "This server only answers requests for this computer."}}, status_code=421)
        origin = request.headers.get("origin")
        own = f"http://{request.headers.get('host', '')}"  # the app's own pages are served from this same address
        if origin is not None and request.method not in SAFE_METHODS and origin not in origins and origin != own:
            return JSONResponse({"detail": {"code": "bad_origin", "hint": "Requests must come from the Super Tutor app."}}, status_code=403)
        response = await call_next(request)
        # No other site may frame the app (clickjacking), when it runs in a plain browser from source.
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
    )

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    app.include_router(api.router, prefix="/api")
    ui = webui_dir if webui_dir is not None else _default_webui()
    if ui is not None:
        # Last, so /api and /health win. html=True serves practice/ as practice/index.html.
        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app


def host_of(url: str) -> str:
    return urlsplit(url).hostname or ""
