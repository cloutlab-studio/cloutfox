"""Cookies, localStorage and the fingerprint probe of a running browser."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from .. import probe
from ..start_page import mark
from .common import (
    ControlError,
)

MAX_COOKIES = 5_000
MAX_STORAGE_CHARS = 2_000_000
_READ_STORAGE = """() => {
    const out = {};
    for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        out[key] = localStorage.getItem(key);
    }
    return out;
}"""
_WRITE_STORAGE = """([items, remove, clear]) => {
    if (clear) localStorage.clear();
    for (const key of remove) localStorage.removeItem(key);
    for (const [key, value] of Object.entries(items)) localStorage.setItem(key, value);
    return localStorage.length;
}"""


def _origin(url: str) -> str | None:
    try:
        parts = urlparse(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    return f"{parts.scheme}://{parts.netloc.rsplit('@', 1)[-1].lower()}"


class StorageMixin:
    async def cookies(self) -> dict[str, Any]:
        """The browser's cookies in Playwright's layout."""
        return {"cookies": await self._context.cookies()}

    async def add_cookies(self, cookies: list[dict[str, Any]]) -> dict[str, Any]:
        if not cookies:
            raise ControlError("No cookies given")
        if len(cookies) > MAX_COOKIES:
            raise ControlError(f"At most {MAX_COOKIES} cookies at once")
        await self._context.add_cookies(cookies)
        return {"imported": len(cookies)}

    async def storage(self, origin: str | None = None) -> dict[str, Any]:
        """localStorage of the sites open in tabs, one entry per origin.

        Read in the page like evaluate: a site can only see it by wrapping its own
        Storage methods. Origins without an open tab are not read, since Playwright
        would open a hidden tab and visit them for that."""
        await self._page()
        wanted = _origin(origin) if origin else None
        if origin and not wanted:
            raise ControlError("origin must be an http or https address")
        out: dict[str, dict[str, str]] = {}
        for page in self._open_pages():
            page_origin = _origin(page.url)
            if not page_origin or page_origin in out or (wanted and page_origin != wanted):
                continue
            try:
                items = await page.evaluate(_READ_STORAGE)
            except Exception:
                continue
            out[page_origin] = {str(k): str(v) for k, v in (items or {}).items()}
        size = sum(len(k) + len(v) for items in out.values() for k, v in items.items())
        if size > MAX_STORAGE_CHARS:
            raise ControlError(
                f"localStorage holds {size} characters; pass origin to read one site"
            )
        return {"origins": [{"origin": o, "local_storage": items} for o, items in out.items()]}

    async def set_storage(
        self,
        items: dict[str, str] | None = None,
        remove: list[str] | None = None,
        clear: bool = False,
    ) -> dict[str, Any]:
        """Change the active tab's localStorage: clear it, remove keys, set items."""
        items = items or {}
        remove = remove or []
        if not (items or remove or clear):
            raise ControlError("Give items to set, keys to remove or clear=true")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in items.items()):
            raise ControlError("items must map text keys to text values")
        size = sum(len(k) + len(v) for k, v in items.items()) + sum(len(k) for k in remove)
        if size > MAX_STORAGE_CHARS:
            raise ControlError(f"localStorage values are limited to {MAX_STORAGE_CHARS} characters")
        page = await self._page()
        origin = _origin(page.url)
        if not origin:
            raise ControlError("The active tab has no site open")
        count = await page.evaluate(_WRITE_STORAGE, [items, remove, clear])
        return {**await self._describe(page), "origin": origin, "keys": count}

    async def probe(self) -> dict[str, Any]:
        """What the browser presents (user agent, platform, screen, WebGL, fonts,
        timezone), read in a background about:blank tab that no site sees."""
        current = await self._page()
        tab = await self._context.new_page()
        mark(tab)
        try:
            return {"probe": await tab.evaluate(probe.script())}
        finally:
            await tab.close()
            if self._current is None or self._current.is_closed():
                self._current = current
