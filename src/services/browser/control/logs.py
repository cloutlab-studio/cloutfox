"""Console messages, page errors and network responses of a page controller."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from .common import (
    ASSET_TYPES,
    ControlError,
    _public,
)


class LogsMixin:
    def _on_console(self, message: Any) -> None:
        location = getattr(message, "location", None) or {}
        self._console.append(
            {
                "time": time.time(),
                "type": message.type,
                "text": message.text[:2000],
                "source": (location.get("url") or "")[:300],
                "_page": getattr(message, "page", None),
            },
        )

    def _on_weberror(self, web_error: Any) -> None:
        error = web_error.error
        self._console.append(
            {
                "time": time.time(),
                "type": "pageerror",
                "text": (getattr(error, "message", None) or str(error))[:2000],
                "source": "",
                "_page": getattr(web_error, "page", None),
            },
        )

    @staticmethod
    def _request_page(request: Any) -> Any:
        try:
            return request.frame.page
        except Exception:
            return None

    def _on_response(self, response: Any) -> None:
        request = response.request
        entry = {
            "time": time.time(),
            "method": request.method,
            "url": response.url[:500],
            "status": response.status,
            "type": request.resource_type,
            "_page": self._request_page(request),
        }
        self._network.append(entry)
        for needle, future in list(self._response_waiters):
            if needle in response.url and not future.done():
                future.set_result(entry)

    def _on_request_failed(self, request: Any) -> None:
        self._network.append(
            {
                "time": time.time(),
                "method": request.method,
                "url": request.url[:500],
                "status": None,
                "type": request.resource_type,
                "failure": request.failure,
                "_page": self._request_page(request),
            },
        )

    async def _wait_response(self, needle: str, timeout: int) -> dict[str, Any]:
        for entry in reversed(self._network):
            if entry["time"] < self._acted_at:
                break
            if entry["status"] is not None and needle in entry["url"]:
                return _public([entry], 1)[0]
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        waiter = (needle, future)
        self._response_waiters.append(waiter)
        try:
            entry = await asyncio.wait_for(future, timeout / 1000)
        except asyncio.TimeoutError:
            raise ControlError(
                f"No response with '{needle}' in its URL within {timeout} ms"
            ) from None
        finally:
            self._response_waiters.remove(waiter)
        return _public([entry], 1)[0]

    def _for_tab(self, entries: Any, tab: str) -> list[dict[str, Any]]:
        if tab == "all":
            return list(entries)
        current = self._current
        return [e for e in entries if e.get("_page") is current]

    async def console(
        self,
        errors_only: bool = False,
        tab: str = "active",
        limit: int = 100,
        clear: bool = False,
    ) -> dict[str, Any]:
        """Console messages and uncaught page errors, newest last."""
        if tab not in ("active", "all"):
            raise ControlError("tab must be 'active' or 'all'")
        await self._page()
        entries = self._for_tab(self._console, tab)
        if errors_only:
            entries = [e for e in entries if e["type"] in ("error", "pageerror")]
        if clear:
            self._console.clear()
        return {"messages": _public(entries, limit)}

    async def network(
        self,
        match: str | None = None,
        failed_only: bool = False,
        include_assets: bool = False,
        tab: str = "active",
        limit: int = 100,
        clear: bool = False,
    ) -> dict[str, Any]:
        """Requests the pages made (method, URL, status, type), newest last.
        Images, fonts, styles and media are left out unless include_assets."""
        if tab not in ("active", "all"):
            raise ControlError("tab must be 'active' or 'all'")
        await self._page()
        entries = self._for_tab(self._network, tab)
        if not include_assets:
            entries = [e for e in entries if e["type"] not in ASSET_TYPES]
        if failed_only:
            entries = [e for e in entries if e["status"] is None or e["status"] >= 400]
        if match:
            entries = [e for e in entries if match in e["url"]]
        if clear:
            self._network.clear()
        return {"requests": _public(entries, limit)}
