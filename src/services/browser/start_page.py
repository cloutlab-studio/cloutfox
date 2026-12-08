"""The CloutFox search page, the new-tab rule and the page marker.

The control server in a runner serves the page on loopback. Browsers reach
loopback without the profile's proxy, so the page loads even behind a SOCKS5
proxy or a WireGuard tunnel. The search form itself is a normal navigation, so
the query leaves through the profile's proxy like any other site.

The page opens when a profile starts with no restored tabs and no start pages,
and in every new tab a person opens. Pages created by an agent, a download, the
fingerprint probe, a warm-up or the app itself are marked and stay blank.
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import pathlib
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from ...core.settings import SEARCH_ENGINES
from ...core.strings import STRINGS

START_PATH = "/__cloutfox/"
START_ATTR = "_cloutfox_no_start_page"
SEARCH_URLS = {
    "duckduckgo": "https://duckduckgo.com/",
    "google": "https://www.google.com/search",
}
DEFAULT_ENGINE = "duckduckgo"
SCAN_SECONDS = 1.0
# The controller marks its pages right after new_page() returns; the page event
# can win that race, so the page event waits a moment before it decides.
SETTLE = 0.05
ENGINE_KEYS = {
    "duckduckgo": "search_page_duckduckgo",
    "google": "search_page_google",
}
THEMES = ("light", "dark")
MOTIONS = ("system", "full", "reduced")
FONTS = {
    "InterTight-Regular.ttf": "InterTight-Regular.ttf",
    "InterTight-Medium.ttf": "InterTight-Medium.ttf",
    "InterTight-SemiBold.ttf": "InterTight-SemiBold.ttf",
    "InterTight-Black.ttf": "InterTight-Black.ttf",
    "IBMPlexMono-Regular.ttf": "IBMPlexMono-Regular.ttf",
    "IBMPlexMono-SemiBold.ttf": "IBMPlexMono-SemiBold.ttf",
}
_BLANKS = {"", "about:blank", "about:newtab", "chrome://newtab", "chrome://newtab/"}
_ROOT = re.compile(r":root\s*\{([^}]*)\}", re.IGNORECASE)
_DARK = re.compile(r":root\[data-theme=[\"']?dark[\"']?\]\s*\{([^}]*)\}", re.IGNORECASE)
_CSS_LINK = re.compile(r"assets/(index-[\w.-]+\.css)")

ROOT = pathlib.Path(__file__).resolve().parents[2]
UI = ROOT / "ui" / "start"
ASSETS = ROOT / "assets"
PANEL_DIST = ROOT / "ui" / "dist"

Say = Callable[[str], None]


class StartPageError(RuntimeError):
    pass


def _short(error: BaseException, limit: int = 200) -> str:
    text = " ".join(str(error).split())
    if "Call log:" in text:
        text = text.split("Call log:", 1)[0].strip()
    return text[:limit]


def _text(lang: str, key: str, **kwargs: object) -> str:
    table = STRINGS.get(lang, STRINGS["en"])
    text = table.get(key) or STRINGS["en"].get(key, key)
    if not kwargs:
        return text
    try:
        return text.format(**kwargs)
    except KeyError:
        return text


def _marker(page: Any) -> Any:
    """Playwright may wrap one page in a new Python object for every event; the
    target behind the wrapper is the same, so the mark goes on that."""
    return getattr(page, "_impl_obj", page)


def mark(page: Any) -> None:
    """Keep the start page out of a page the app or an agent created."""
    with contextlib.suppress(Exception):
        setattr(_marker(page), START_ATTR, True)


def is_marked(page: Any) -> bool:
    return bool(getattr(_marker(page), START_ATTR, False))


def is_start_url(url: str) -> bool:
    """True for the page's own URL on loopback: it must not be saved as a tab."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return (
        parsed.scheme in ("http", "https")
        and parsed.hostname in ("127.0.0.1", "::1", "localhost")
        and parsed.path.startswith(START_PATH)
    )


def _is_blank(url: str) -> bool:
    url = (url or "").strip()
    return url in _BLANKS or url.startswith("chrome://new-tab-page")


def _panel_tokens() -> str:
    """The panel's own :root and dark blocks, so the page uses the same tokens."""
    path = None
    index = PANEL_DIST / "index.html"
    if index.is_file():
        match = _CSS_LINK.search(index.read_text(encoding="utf-8", errors="replace"))
        if match:
            path = PANEL_DIST / "assets" / match.group(1)
    if path is None or not path.is_file():
        files = sorted((PANEL_DIST / "assets").glob("index-*.css"))
        path = files[-1] if files else None
    if path is None or not path.is_file():
        raise StartPageError("the panel CSS is missing")
    css = path.read_text(encoding="utf-8", errors="replace")
    root = _ROOT.search(css)
    dark = _DARK.search(css)
    if root is None:
        raise StartPageError("the panel tokens are missing")
    return root.group(0) + ("\n" + dark.group(0) if dark else "")


class StartPage:
    """One running profile's search page, rendered for the control server."""

    def __init__(self, profile: str, opts: dict[str, Any], say: Say) -> None:
        self.profile = str(profile)
        self.say = say
        lang = opts.get("lang")
        self.lang = lang if isinstance(lang, str) and lang in STRINGS else "en"
        theme = opts.get("theme")
        self.theme = theme if theme in THEMES else "light"
        motion = opts.get("motion")
        self.motion = motion if motion in MOTIONS else "system"
        engine = opts.get("engine")
        self.engine = engine if engine in SEARCH_ENGINES else DEFAULT_ENGINE
        try:
            self._template = (UI / "start.html").read_text(encoding="utf-8")
            self._css = (UI / "start.css").read_text(encoding="utf-8")
            self._tokens = _panel_tokens()
            self._icon = (ASSETS / "icon.png").read_bytes()
        except OSError as e:
            raise StartPageError(f"the start page assets are missing: {e}") from e
        self._opening: set[int] = set()
        self._scan_task: asyncio.Task | None = None

    def url(self, port: int) -> str:
        return f"http://127.0.0.1:{int(port)}{START_PATH}start"

    def html(self) -> str:
        lang = self.lang
        default_label = _text(lang, ENGINE_KEYS[self.engine])
        other_engine = next(e for e in SEARCH_ENGINES if e != self.engine)
        other_label = _text(lang, ENGINE_KEYS[other_engine])
        values = {
            "lang": lang,
            "theme": self.theme,
            "motion": self.motion,
            "title": html.escape(f"CloutFox · {self.profile}"),
            "label": html.escape(_text(lang, "start_page_label")),
            "profile_label": html.escape(_text(lang, "start_page_profile")),
            "profile": html.escape(self.profile),
            "heading": html.escape(_text(lang, "start_page_heading")),
            "placeholder": html.escape(_text(lang, "start_page_placeholder")),
            "default_url": SEARCH_URLS[self.engine],
            "default_label": html.escape(default_label),
            "default_class": " is-default",
            "other_url": SEARCH_URLS[other_engine],
            "other_label": html.escape(other_label),
            "other_class": "",
            "enter_hint": html.escape(_text(lang, "start_page_enter", engine=default_label)),
            "address_hint": html.escape(_text(lang, "start_page_address")),
            "subtitle": html.escape(_text(lang, "app_subtitle")),
        }
        return self._template.format_map(values)

    def css(self) -> str:
        return self._css

    def tokens(self) -> str:
        return self._tokens

    def icon(self) -> bytes:
        return self._icon

    def font(self, name: str) -> bytes | None:
        if name not in FONTS:
            return None
        try:
            return (ASSETS / "fonts" / FONTS[name]).read_bytes()
        except OSError:
            return None

    async def open(self, page: Any, url: str) -> None:
        await page.goto(url, wait_until="domcontentloaded", timeout=10_000)
        with contextlib.suppress(Exception):
            await page.focus("input#q")

    async def open_first(self, context: Any, port: int) -> None:
        page = context.pages[0] if context.pages else await context.new_page()
        await self.open(page, self.url(port))
        with contextlib.suppress(Exception):
            await page.bring_to_front()

    def watch(self, context: Any, port: int) -> None:
        url = self.url(port)

        def on_page(page: Any) -> None:
            asyncio.ensure_future(self._open_if_blank(page, url))

        context.on("page", on_page)
        self._scan_task = asyncio.ensure_future(self._scan(context, url))

    async def _scan(self, context: Any, url: str) -> None:
        """The page event is the normal path; the scan catches a native tab that
        did not announce itself."""
        while True:
            await asyncio.sleep(SCAN_SECONDS)
            try:
                pages = list(context.pages)
            except Exception:
                return
            for page in pages:
                if not page.is_closed() and not is_marked(page) and _is_blank(page.url):
                    await self._open_if_blank(page, url)

    async def _open_if_blank(self, page: Any, url: str) -> None:
        key = id(_marker(page))
        if key in self._opening:
            return
        self._opening.add(key)
        try:
            await asyncio.sleep(SETTLE)
            if is_marked(page) or page.is_closed():
                return
            if await page.opener() is not None:
                return
            if is_marked(page) or page.is_closed():
                return
            if not _is_blank(page.url):
                return
            await self.open(page, url)
        except Exception as e:
            self.say(f"Start page: {type(e).__name__}: {_short(e)}")
        finally:
            self._opening.discard(key)


def from_options(opts: Any, profile: str, say: Say) -> StartPage | None:
    """A page for these launch options, or None when it is turned off or broken."""
    if not isinstance(opts, dict) or not opts.get("enabled"):
        return None
    try:
        return StartPage(profile, opts, say)
    except Exception as e:
        say(f"Start page skipped: {_short(e)}")
        return None
