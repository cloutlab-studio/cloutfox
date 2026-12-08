"""Downloads of a page controller: every file the browser saves is kept."""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

from ..start_page import mark
from .common import (
    KEEP_DOWNLOADS,
    MAX_DOWNLOAD_BYTES,
    ControlError,
    _check_url,
    _public,
    _target,
)
from .files import (
    _is_text,
    _name_from,
    _read_text,
    _reserve,
    _safe_name,
)


class DownloadsMixin:
    def _on_download(self, download: Any) -> None:
        self._save(download)

    def _save(self, download: Any) -> asyncio.Future:
        """Keep a download in the profile's folder; Playwright deletes its own copy
        when the browser closes. Every download is kept, the person's too."""
        task = self._saving.get(download)
        if task is None:
            task = asyncio.ensure_future(self._save_download(download))
            self._saving[download] = task
            while len(self._saving) > KEEP_DOWNLOADS:
                self._saving.pop(next(iter(self._saving)))
        return task

    async def _save_download(self, download: Any) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "time": time.time(),
            "name": _safe_name(download.suggested_filename or "download"),
            "url": download.url,
            "state": "in_progress",
            "path": None,
            "size": None,
        }
        self._downloads.append(entry)
        if not self._downloads_dir:
            entry["state"] = "not_saved"
            return entry
        path = None
        try:
            path = _reserve(self._downloads_dir, entry["name"])
            await download.save_as(path)
            size = os.path.getsize(path)
            if size > MAX_DOWNLOAD_BYTES:
                os.remove(path)
                entry.update(
                    state="failed",
                    error=f"larger than {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB",
                )
                return entry
            entry.update(state="done", path=path, name=os.path.basename(path))
            entry["size"] = size
        except Exception as e:
            if path and os.path.exists(path) and os.path.getsize(path) == 0:
                os.remove(path)
            entry.update(state="failed", error=" ".join(str(e).split())[:200])
        return entry

    # --- console and network ----------------------------------------------

    async def download(
        self,
        url: str | None = None,
        selector: str | None = None,
        timeout: int = 60_000,
        max_chars: int = 20_000,
    ) -> dict[str, Any]:
        """Save a file the way the browser gets it: click `selector` and catch the
        download, or open `url` in a background tab (same proxy, cookies and TLS as
        the profile). Returns the saved path and, for text files, the text."""
        if bool(url) == bool(selector):
            raise ControlError("Give either a url or a selector")
        if selector:
            page = await self._page()
            async with page.expect_download(timeout=timeout) as info:
                await page.locator(_target(selector)).first.click(timeout=timeout)
            entry = await asyncio.wait_for(self._save(await info.value), timeout / 1000)
            return self._download_result(entry, "", max_chars)
        return await self._download_url(_check_url(url or ""), timeout, max_chars)

    async def _download_url(self, url: str, timeout: int, max_chars: int) -> dict[str, Any]:
        if not url.lower().startswith(("http://", "https://")):
            raise ControlError("Only http and https URLs can be downloaded")
        current = await self._page()
        tab = await self._context.new_page()
        mark(tab)
        started: asyncio.Future = asyncio.get_running_loop().create_future()
        tab.on("download", lambda d: started.done() or started.set_result(d))
        try:
            response = None
            try:
                response = await tab.goto(url, timeout=timeout)
            except Exception:
                # A file sent as an attachment aborts the navigation.
                await asyncio.wait([started], timeout=3)
                if not started.done():
                    raise
            if started.done():
                entry = await asyncio.wait_for(self._save(started.result()), timeout / 1000)
                return self._download_result(entry, "", max_chars)
            if response is None:
                raise ControlError("The page gave no response")
            content_type = response.headers.get("content-type", "")
            length = response.headers.get("content-length", "")
            if length.isdigit() and int(length) > MAX_DOWNLOAD_BYTES:
                raise ControlError(f"Larger than {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB")
            body = await response.body()
            if len(body) > MAX_DOWNLOAD_BYTES:
                raise ControlError(f"Larger than {MAX_DOWNLOAD_BYTES // 1024 // 1024} MB")
            if not self._downloads_dir:
                raise ControlError("Downloads are not available in this browser")
            path = _reserve(self._downloads_dir, _name_from(response.url, content_type))
            with open(path, "wb") as f:
                f.write(body)
            entry = {
                "time": time.time(),
                "name": os.path.basename(path),
                "url": response.url,
                "state": "done",
                "path": path,
                "size": len(body),
                "status": response.status,
            }
            self._downloads.append(entry)
            return self._download_result(entry, content_type, max_chars)
        finally:
            await tab.close()
            if self._current is None or self._current.is_closed():
                self._current = current

    def _download_result(
        self, entry: dict[str, Any], content_type: str, max_chars: int
    ) -> dict[str, Any]:
        result = dict(entry)
        if result.get("state") == "failed":
            raise ControlError(f"Download failed: {result.get('error', '')}")
        path = result.get("path")
        if path and max_chars > 0 and _is_text(content_type, path):
            result["text"], result["truncated"] = _read_text(path, max_chars)
        return result

    async def downloads(self, limit: int = 20, clear: bool = False) -> dict[str, Any]:
        """Files this browser downloaded since it started, newest last."""
        items = _public(self._downloads, limit)
        if clear:
            self._downloads.clear()
        return {"folder": self._downloads_dir, "downloads": items}
