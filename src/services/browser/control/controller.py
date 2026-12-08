"""The page controller: runs control actions against a Playwright BrowserContext."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import os
import time
from collections import deque
from typing import Any

from .. import challenge, compact
from ..start_page import mark
from .common import (
    KEEP_CONSOLE,
    KEEP_DOWNLOADS,
    KEEP_NETWORK,
    MAX_FULL_PAGE_HEIGHT,
    MAX_PAUSE_MS,
    MAX_TEXT,
    ControlError,
    _check_files,
    _check_url,
    _target,
    _truncate,
)
from .downloads import DownloadsMixin
from .logs import LogsMixin
from .storage import StorageMixin

# Actions after which a page may send the requests wait_for(response=...) looks for.
_ACTING = frozenset(
    {
        "navigate",
        "back",
        "forward",
        "reload",
        "click",
        "type",
        "press",
        "click_at",
        "keyboard_type",
        "select",
        "drag",
        "upload",
        "fill_form",
        "evaluate",
        "tab_new",
        "download",
    }
)
# Actions that can report what they changed on the page (changes=true).
_WATCHED = frozenset(
    {
        "navigate",
        "click",
        "type",
        "press",
        "click_at",
        "keyboard_type",
        "hover",
        "scroll",
        "select",
        "drag",
        "fill_form",
    }
)
SETTLE_STEP = 0.25
SETTLE_STEPS = 4
_TRUE = ("true", "1", "yes", "on", "checked")
_FIELD_KIND = """e => e instanceof HTMLSelectElement ? 'select'
    : e instanceof HTMLInputElement && (e.type === 'checkbox' || e.type === 'radio') ? 'check'
    : 'fill'"""


class PageController(DownloadsMixin, LogsMixin, StorageMixin):
    """Executes control actions against a Playwright BrowserContext."""

    def __init__(self, context: Any, downloads_dir: str | None = None) -> None:
        self._context = context
        self._current: Any = None
        self._dialog_accept = False
        self._prompt_text: str | None = None
        self._dialogs: deque[dict[str, Any]] = deque(maxlen=20)
        self._downloads_dir = downloads_dir
        self._downloads: deque[dict[str, Any]] = deque(maxlen=KEEP_DOWNLOADS)
        self._saving: dict[Any, asyncio.Future] = {}
        self._console: deque[dict[str, Any]] = deque(maxlen=KEEP_CONSOLE)
        self._network: deque[dict[str, Any]] = deque(maxlen=KEEP_NETWORK)
        # When the last action that can make the page send requests started, and
        # who waits for a response: wait_for(response=...) after a click must also
        # see the reply that came before it was called.
        self._acted_at = 0.0
        self._response_waiters: list[tuple[str, asyncio.Future]] = []
        # The last whole-page snapshot of a tab and its URL: changes are counted from it.
        self._seen: tuple[Any, str, str] | None = None
        on = getattr(context, "on", None)
        if on is not None:
            on("dialog", self._on_dialog)
            on("page", self._watch_page)
            on("console", self._on_console)
            on("weberror", self._on_weberror)
            on("response", self._on_response)
            on("requestfailed", self._on_request_failed)
            for page in list(getattr(context, "pages", [])):
                self._watch_page(page)

    def _watch_page(self, page: Any) -> None:
        on = getattr(page, "on", None)
        if on is not None:
            on("download", self._on_download)

    async def _on_dialog(self, dialog: Any) -> None:
        # With a listener attached Playwright no longer dismisses dialogs itself.
        self._dialogs.append(
            {"type": dialog.type, "message": dialog.message, "accepted": self._dialog_accept},
        )
        try:
            if self._dialog_accept:
                await dialog.accept(self._prompt_text or "")
            else:
                await dialog.dismiss()
        except Exception:
            pass

    # --- page selection ---------------------------------------------------

    def _open_pages(self) -> list[Any]:
        return [p for p in self._context.pages if not p.is_closed()]

    async def _page(self) -> Any:
        pages = self._open_pages()
        if self._current is not None and not self._current.is_closed():
            return self._current
        if pages:
            self._current = pages[-1]
            return self._current
        self._current = await self._context.new_page()
        mark(self._current)
        return self._current

    async def _describe(self, page: Any) -> dict[str, Any]:
        out = {"url": page.url, "title": await page.title()}
        frames = [f.url for f in getattr(page, "frames", [])[1:]]
        kind = challenge.detect(out["url"], out["title"], frames)
        if kind:
            out["challenge"] = kind
            out["challenge_hint"] = challenge.HINT
        return out

    # --- actions ----------------------------------------------------------

    async def navigate(self, url: str, wait_until: str = "load") -> dict[str, Any]:
        page = await self._page()
        await page.goto(_check_url(url), wait_until=wait_until)
        return await self._describe(page)

    async def back(self) -> dict[str, Any]:
        page = await self._page()
        await page.go_back()
        return await self._describe(page)

    async def forward(self) -> dict[str, Any]:
        page = await self._page()
        await page.go_forward()
        return await self._describe(page)

    async def reload(self) -> dict[str, Any]:
        page = await self._page()
        await page.reload()
        return await self._describe(page)

    async def snapshot(
        self,
        max_chars: int = MAX_TEXT,
        refs: bool = True,
        mode: str = "compact",
        selector: str | None = None,
        find: str | None = None,
        offset: int = 0,
        changes: bool = False,
    ) -> dict[str, Any]:
        """Accessibility tree of the page with refs (e12, f1e3 inside an iframe)
        that the other actions accept in place of a selector.

        mode: compact (default) drops layout wrappers, URLs and repeated text;
        interactive keeps what can be clicked or typed into, under its headings;
        full is Playwright's tree as is. selector limits it to one element, find
        to the lines containing a text, offset pages through a long result, and
        changes returns only what differs from the previous snapshot of the tab.
        The tree is read in Playwright's isolated world; the page runs nothing."""
        if mode not in compact.MODES:
            raise ControlError(f"mode must be one of {', '.join(compact.MODES)}")
        page = await self._page()
        if not refs:
            aria = await page.locator("body").aria_snapshot()
            aria, truncated = _truncate(aria, max_chars)
            return {**await self._describe(page), "snapshot": aria, "truncated": truncated}
        if selector:
            aria = await page.locator(_target(selector)).first.aria_snapshot(mode="ai")
        else:
            aria = await page.aria_snapshot(mode="ai")
        whole = not selector and not find and offset <= 0
        return await self._view(page, aria, mode, find, offset, max_chars, changes and whole, whole)

    async def _view(
        self,
        page: Any,
        aria: str,
        mode: str,
        find: str | None,
        offset: int,
        max_chars: int,
        changes: bool,
        remember: bool,
    ) -> dict[str, Any]:
        seen = self._seen
        if remember:
            self._seen = (page, page.url, aria)
        lines = compact.render_lines(aria, mode)
        result = await self._describe(page)
        if changes and seen is not None and seen[0] is page:
            diff, added, removed = compact.changes(compact.render_lines(seen[2], mode), lines)
            text = "\n".join(diff)
            if len(text) <= min(max_chars, sum(len(line) + 1 for line in lines) // 2):
                return {**result, "changes": text, "added": added, "removed": removed}
        if find:
            lines = compact.find(lines, find)
        text, next_offset = compact.page(lines, max(offset, 0), max_chars)
        result.update(snapshot=text, truncated=next_offset is not None)
        if next_offset is not None:
            result["next_offset"] = next_offset
        return result

    async def _settled(self, page: Any) -> str:
        """The page's tree once it stops changing, for at most about a second."""
        with contextlib.suppress(Exception):
            await page.wait_for_load_state("domcontentloaded", timeout=5_000)
        aria = await page.aria_snapshot(mode="ai")
        for _ in range(SETTLE_STEPS):
            await asyncio.sleep(SETTLE_STEP)
            latest = await page.aria_snapshot(mode="ai")
            if latest == aria:
                break
            aria = latest
        return aria

    async def text(self, selector: str = "body", max_chars: int = MAX_TEXT) -> dict[str, Any]:
        page = await self._page()
        content = await page.locator(_target(selector)).first.inner_text()
        content, truncated = _truncate(content, max_chars)
        return {"text": content, "truncated": truncated}

    async def click(self, selector: str, timeout: int = 10_000) -> dict[str, Any]:
        page = await self._page()
        await page.locator(_target(selector)).first.click(timeout=timeout)
        return await self._describe(page)

    async def type(
        self,
        selector: str,
        text: str,
        submit: bool = False,
        clear: bool = True,
        timeout: int = 10_000,
        delay: float = 0,
    ) -> dict[str, Any]:
        page = await self._page()
        field = page.locator(_target(selector)).first
        if clear and not delay:
            await field.fill(text, timeout=timeout)
        else:
            if clear:
                await field.fill("", timeout=timeout)
            await field.press_sequentially(text, delay=delay, timeout=timeout)
        if submit:
            await field.press("Enter")
        return await self._describe(page)

    async def press(self, key: str, selector: str | None = None) -> dict[str, Any]:
        page = await self._page()
        if selector:
            await page.locator(_target(selector)).first.press(key)
        else:
            await page.keyboard.press(key)
        return await self._describe(page)

    async def click_at(self, x: float, y: float) -> dict[str, Any]:
        """Click viewport coordinates, as seen on a screenshot of the active tab."""
        page = await self._page()
        await page.mouse.click(x, y)
        return await self._describe(page)

    async def keyboard_type(self, text: str, delay: float = 0) -> dict[str, Any]:
        """Type into whatever element has focus."""
        page = await self._page()
        await page.keyboard.type(text, delay=delay)
        return await self._describe(page)

    async def hover(self, selector: str, timeout: int = 10_000) -> dict[str, Any]:
        page = await self._page()
        await page.locator(_target(selector)).first.hover(timeout=timeout)
        return await self._describe(page)

    async def scroll(
        self,
        dy: float = 600,
        dx: float = 0,
        selector: str | None = None,
        timeout: int = 10_000,
    ) -> dict[str, Any]:
        """Scroll an element into view, or turn the mouse wheel over the viewport centre."""
        page = await self._page()
        if selector:
            await page.locator(_target(selector)).first.scroll_into_view_if_needed(timeout=timeout)
        else:
            size = await page.evaluate("() => [innerWidth, innerHeight]")
            await page.mouse.move(size[0] / 2, size[1] / 2)
            await page.mouse.wheel(dx, dy)
            await asyncio.sleep(0.3)
        position = await page.evaluate(
            "() => ({x: scrollX, y: scrollY, height: document.documentElement.scrollHeight,"
            " viewport: innerHeight})",
        )
        return {**await self._describe(page), "scroll": position}

    async def select(
        self, selector: str, values: list[str], timeout: int = 10_000
    ) -> dict[str, Any]:
        """Pick options of a <select> by value or visible label."""
        page = await self._page()
        chosen = await page.locator(_target(selector)).first.select_option(values, timeout=timeout)
        return {**await self._describe(page), "selected": chosen}

    async def drag(self, source: str, target: str, timeout: int = 10_000) -> dict[str, Any]:
        page = await self._page()
        await page.locator(_target(source)).first.drag_to(
            page.locator(_target(target)).first, timeout=timeout
        )
        return await self._describe(page)

    async def upload(
        self,
        paths: list[str],
        selector: str = "input[type=file]",
        timeout: int = 15_000,
    ) -> dict[str, Any]:
        """Attach local files to a file input, or to the file picker a button opens."""
        files = _check_files(paths)
        page = await self._page()
        target = page.locator(_target(selector)).first
        is_input = await target.evaluate(
            "e => e instanceof HTMLInputElement && e.type === 'file'",
            timeout=timeout,
        )
        if is_input:
            await target.set_input_files(files, timeout=timeout)
        else:
            async with page.expect_file_chooser(timeout=timeout) as chooser_info:
                await target.click(timeout=timeout)
            chooser = await chooser_info.value
            await chooser.set_files(files, timeout=timeout)
        return {**await self._describe(page), "uploaded": [os.path.basename(f) for f in files]}

    async def pause(self, ms: int) -> dict[str, Any]:
        """Wait a fixed time, e.g. to let an upload finish or to pace actions."""
        if not 0 < ms <= MAX_PAUSE_MS:
            raise ControlError(f"ms must be between 1 and {MAX_PAUSE_MS}")
        await asyncio.sleep(ms / 1000)
        page = await self._page()
        return await self._describe(page)

    async def dialogs(
        self, accept: bool | None = None, prompt_text: str | None = None
    ) -> dict[str, Any]:
        """Recent alert/confirm/prompt dialogs; optionally change how the next ones are answered."""
        if accept is not None:
            self._dialog_accept = accept
            self._prompt_text = prompt_text
        return {"accept": self._dialog_accept, "recent": list(self._dialogs)}

    async def wait_for(
        self,
        selector: str | None = None,
        state: str = "visible",
        load_state: str | None = None,
        url: str | None = None,
        response: str | None = None,
        timeout: int = 15_000,
    ) -> dict[str, Any]:
        """Wait for a response whose URL contains `response` (one that came after the
        last action counts), for the tab's URL to contain `url`, for a load state and
        for an element to reach a state; any combination, in that order."""
        if not (selector or load_state or url or response):
            raise ControlError("Give a selector, a load_state, a url or a response to wait for")
        page = await self._page()
        out: dict[str, Any] = {}
        if response:
            out["response"] = await self._wait_response(response, timeout)
        if url:
            await page.wait_for_url(lambda current: url in current, timeout=timeout)
        if load_state:
            await page.wait_for_load_state(load_state, timeout=timeout)
        if selector:
            await page.locator(_target(selector)).first.wait_for(state=state, timeout=timeout)
        return {**await self._describe(page), **out}

    async def fill_form(
        self, fields: list[dict[str, Any]], timeout: int = 10_000
    ) -> dict[str, Any]:
        """Fill several fields in one call. Text fields get the value, checkboxes and
        radios are checked by "true" or cleared by "false", selects pick the option
        by value or label."""
        if not fields:
            raise ControlError("Give at least one field")
        page = await self._page()
        filled: list[dict[str, str]] = []
        for i, field in enumerate(fields):
            selector = field.get("selector") if isinstance(field, dict) else None
            value = field.get("value") if isinstance(field, dict) else None
            if not isinstance(selector, str) or not selector or not isinstance(value, str):
                raise ControlError(f"Field {i + 1}: give a selector and a text value")
            target = page.locator(_target(selector)).first
            try:
                kind = await target.evaluate(_FIELD_KIND, timeout=timeout)
                if kind == "select":
                    await target.select_option(value, timeout=timeout)
                elif kind == "check":
                    on = value.strip().lower() in _TRUE
                    await target.set_checked(on, timeout=timeout)
                else:
                    await target.fill(value, timeout=timeout)
            except ControlError:
                raise
            except Exception as e:
                message = " ".join(str(e).split()).split("Call log:", 1)[0].strip()
                raise ControlError(
                    f"Field {i + 1} ({selector}): {message[:300]}; "
                    f"{len(filled)} field(s) before it were filled"
                ) from e
            filled.append({"selector": selector, "kind": kind})
        return {**await self._describe(page), "filled": filled}

    async def screenshot(
        self, full_page: bool = False, selector: str | None = None
    ) -> dict[str, Any]:
        page = await self._page()
        if selector:
            if full_page:
                raise ControlError("Give either full_page or a selector")
            png = await page.locator(_target(selector)).first.screenshot(type="png", timeout=10_000)
            return {**await self._describe(page), "png_base64": base64.b64encode(png).decode()}
        if full_page:
            height = await page.evaluate("() => document.documentElement.scrollHeight")
            if height > MAX_FULL_PAGE_HEIGHT:
                raise ControlError(
                    f"Page is {height}px tall; full-page screenshots are limited to "
                    f"{MAX_FULL_PAGE_HEIGHT}px. Scroll and take viewport screenshots instead.",
                )
        png = await page.screenshot(full_page=full_page, type="png")
        return {**await self._describe(page), "png_base64": base64.b64encode(png).decode()}

    async def evaluate(self, script: str) -> dict[str, Any]:
        page = await self._page()
        return {"result": await page.evaluate(script)}

    async def tabs(self) -> dict[str, Any]:
        current = await self._page()
        pages = self._open_pages()
        return {
            "tabs": [
                {"index": i, "url": p.url, "title": await p.title(), "active": p is current}
                for i, p in enumerate(pages)
            ],
        }

    async def tab_new(self, url: str | None = None) -> dict[str, Any]:
        self._current = await self._context.new_page()
        mark(self._current)
        if url:
            await self._current.goto(_check_url(url))
        return await self.tabs()

    async def tab_select(self, index: int) -> dict[str, Any]:
        pages = self._open_pages()
        if not 0 <= index < len(pages):
            raise ControlError(f"No tab at index {index}")
        self._current = pages[index]
        await self._current.bring_to_front()
        return await self.tabs()

    async def tab_close(self, index: int) -> dict[str, Any]:
        pages = self._open_pages()
        if not 0 <= index < len(pages):
            raise ControlError(f"No tab at index {index}")
        if len(pages) == 1:
            # Closing the last tab closes the profile's browser.
            raise ControlError("Cannot close the last tab; stop the profile instead")
        await pages[index].close()
        self._current = None
        return await self.tabs()

    async def bring_to_front(self) -> dict[str, Any]:
        """Raise the current tab's window, e.g. for a person to take over."""
        page = await self._page()
        await page.bring_to_front()
        return await self._describe(page)

    ACTIONS = (
        "navigate",
        "back",
        "forward",
        "reload",
        "snapshot",
        "text",
        "click",
        "type",
        "press",
        "click_at",
        "keyboard_type",
        "hover",
        "scroll",
        "select",
        "drag",
        "upload",
        "pause",
        "dialogs",
        "wait_for",
        "fill_form",
        "download",
        "downloads",
        "console",
        "network",
        "screenshot",
        "evaluate",
        "cookies",
        "add_cookies",
        "storage",
        "set_storage",
        "probe",
        "tabs",
        "tab_new",
        "tab_select",
        "tab_close",
        "bring_to_front",
    )

    async def dispatch(self, action: str, params: dict[str, Any]) -> Any:
        if action not in self.ACTIONS:
            raise ControlError(f"Unknown action '{action}'")
        watch = action in _WATCHED and bool(params.get("changes"))
        if action in _WATCHED:
            params = {k: v for k, v in params.items() if k != "changes"}
        if watch:
            page = await self._page()
            # A tab that went to another URL since its last snapshot needs a new baseline,
            # or the diff would be against the old page and come back as a whole snapshot.
            if self._seen is None or self._seen[0] is not page or self._seen[1] != page.url:
                self._seen = (page, page.url, await page.aria_snapshot(mode="ai"))
        if action in _ACTING:
            self._acted_at = time.time()
        try:
            result = await getattr(self, action)(**params)
        except TypeError as e:
            raise ControlError(f"Invalid parameters for '{action}': {e}") from e
        if watch and isinstance(result, dict):
            page = await self._page()
            aria = await self._settled(page)
            view = await self._view(page, aria, "compact", None, 0, MAX_TEXT, True, True)
            for key in ("changes", "added", "removed", "snapshot", "truncated", "next_offset"):
                if key in view:
                    result[key] = view[key]
            result.update(url=view["url"], title=view["title"])
        return result
