"""The loopback HTTP server a runner starts next to its browser."""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Any

from aiohttp import web

from ..start_page import START_PATH, StartPage
from .common import (
    TOKEN_HEADER,
    ControlError,
)
from .controller import PageController

_CSP = (
    "default-src 'none'; style-src 'self'; font-src 'self'; img-src 'self'; "
    "form-action https://duckduckgo.com https://www.google.com; "
    "base-uri 'none'; frame-ancestors 'none'"
)


def _authorized(request: web.Request, token: str) -> bool:
    return secrets.compare_digest(request.headers.get(TOKEN_HEADER, ""), token)


def _loopback_host(host: str) -> bool:
    host = (host or "").strip().lower()
    if host.startswith("["):
        name = host[1 : host.find("]")] if "]" in host else host
    else:
        name = host.rsplit(":", 1)[0]
    return name in ("127.0.0.1", "localhost", "::1")


@web.middleware
async def _loopback_only(
    request: web.Request, handler: Callable[[web.Request], Any]
) -> web.StreamResponse:
    if not _loopback_host(request.host):
        return web.json_response({"ok": False, "error": "forbidden"}, status=403)
    return await handler(request)


def _page_headers() -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Content-Security-Policy": _CSP,
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Cross-Origin-Opener-Policy": "same-origin",
    }


def _asset_headers() -> dict[str, str]:
    return {
        "Cache-Control": "max-age=3600",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
    }


def build_app(
    controller: PageController,
    token: str,
    on_shutdown: Callable[[], None] | None = None,
    start_page: StartPage | None = None,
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

    async def page(request: web.Request) -> web.Response:
        if start_page is None:
            return web.Response(status=404)
        return web.Response(
            text=start_page.html(), content_type="text/html", headers=_page_headers()
        )

    async def page_css(request: web.Request) -> web.Response:
        if start_page is None:
            return web.Response(status=404)
        return web.Response(
            text=start_page.css(), content_type="text/css", headers=_asset_headers()
        )

    async def page_tokens(request: web.Request) -> web.Response:
        if start_page is None:
            return web.Response(status=404)
        return web.Response(
            text=start_page.tokens(), content_type="text/css", headers=_asset_headers()
        )

    async def page_icon(request: web.Request) -> web.Response:
        if start_page is None:
            return web.Response(status=404)
        return web.Response(
            body=start_page.icon(), content_type="image/png", headers=_asset_headers()
        )

    async def page_font(request: web.Request) -> web.Response:
        if start_page is None:
            return web.Response(status=404)
        data = start_page.font(request.match_info.get("name", ""))
        if data is None:
            return web.Response(status=404)
        return web.Response(body=data, content_type="font/ttf", headers=_asset_headers())

    app = web.Application(
        client_max_size=4 * 1024 * 1024,
        middlewares=[_loopback_only],
    )
    app.router.add_post("/action", handle)
    app.router.add_post("/shutdown", shutdown)
    if start_page is not None:
        app.router.add_get(START_PATH + "start", page)
        app.router.add_get(START_PATH + "start.css", page_css)
        app.router.add_get(START_PATH + "tokens.css", page_tokens)
        app.router.add_get(START_PATH + "icon.png", page_icon)
        app.router.add_get(START_PATH + "fonts/{name}", page_font)
    return app


async def serve(
    context: Any,
    on_shutdown: Callable[[], None] | None = None,
    downloads_dir: str | None = None,
    start_page: StartPage | None = None,
) -> tuple[web.AppRunner, int, str]:
    """Start the control server for a context. Returns (runner, port, token).

    `on_shutdown` is called on an authorized `POST /shutdown`; downloads are kept
    in `downloads_dir`; `start_page` adds the loopback search page."""
    token = secrets.token_urlsafe(24)
    app = build_app(PageController(context, downloads_dir), token, on_shutdown, start_page)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, port, token
