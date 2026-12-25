"""Serves the built web pages from web/dist. The pages get all their data from the API."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

NOT_BUILT = """<!doctype html><title>Not built yet</title>
<p>The web pages are not built yet. Run <code>npm install</code> and <code>npm run build</code>
in the <code>web</code> folder, then reload this page.</p>"""

HEADERS = {
    # Always ask for the newest page. The files it uses have unique names and are kept forever.
    "Cache-Control": "no-cache",
    # Nothing may run, load or connect except what comes from this server.
    "Content-Security-Policy": (
        "default-src 'self'; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


class BuiltFiles(StaticFiles):
    """Files whose name changes whenever their content does, so browsers can keep them."""

    async def check_config(self) -> None:
        """Before the first build there is no folder: answer 404 instead of failing."""

    async def get_response(self, path: str, scope: dict) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def add_web_pages(app: FastAPI) -> None:
    app.mount("/assets", BuiltFiles(directory=DIST / "assets", check_dir=False), name="assets")

    # Every address below /admin is the same page: it decides itself which screen to show.
    @app.get("/admin", include_in_schema=False)
    @app.get("/admin/{path:path}", include_in_schema=False)
    def admin_page(_: Request) -> Response:
        page = DIST / "admin" / "index.html"
        if not page.is_file():
            return HTMLResponse(NOT_BUILT, status_code=503)
        return FileResponse(page, headers=HEADERS)
