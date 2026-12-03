"""The loopback HTTP server a runner starts next to its browser."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Any

from aiohttp import web

from .common import (
    TOKEN_HEADER,
    ControlError,
)
from .controller import PageController


def _authorized(request: web.Request, token: str) -> bool:
    return secrets.compare_digest(request.headers.get(TOKEN_HEADER, ""), token)


def build_app(
    controller: PageController, token: str, on_shutdown: Callable[[], None] | None = None
) -> web.Application:
    async def handle(request: web.Request) -> web.Response:
        if not _authorized(request, token):
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
        try:
            body = await request.json()
            result = await controller.dispatch(body.get("action", ""), body.get("params") or {})
        except ControlError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        except Exception as e:  # Playwright timeouts, navigation errors, JS errors
            message = " ".join(str(e).split())
            if "Call log:" in message:
                message = message.split("Call log:", 1)[0].strip()
            return web.json_response(
                {"ok": False, "error": f"{type(e).__name__}: {message[:500]}"},
                status=422,
            )
        return web.json_response({"ok": True, "result": result})

    async def shutdown(request: web.Request) -> web.Response:
        if not _authorized(request, token):
            return web.json_response({"ok": False, "error": "unauthorized"}, status=401)
        if on_shutdown is None:
            return web.json_response({"ok": False, "error": "not supported"}, status=404)
        on_shutdown()
        return web.json_response({"ok": True, "result": None})

    app = web.Application(client_max_size=4 * 1024 * 1024)
    app.router.add_post("/action", handle)
    app.router.add_post("/shutdown", shutdown)
    return app


async def serve(
    context: Any,
    on_shutdown: Callable[[], None] | None = None,
    downloads_dir: str | None = None,
) -> tuple[web.AppRunner, int, str]:
    """Start the control server for a context. Returns (runner, port, token).

    `on_shutdown` is called on an authorized `POST /shutdown`; downloads are kept
    in `downloads_dir`."""
    token = secrets.token_urlsafe(24)
    app = build_app(PageController(context, downloads_dir), token, on_shutdown)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, token
