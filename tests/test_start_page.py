"""The CloutFox search page, its loopback server and the new-tab rule."""

import asyncio
import pathlib

import pytest
from aiohttp.test_utils import TestClient, TestServer

from src.services.browser import session, start_page
from src.services.browser.control import PageController, build_app

OPTIONS = {
    "enabled": True,
    "lang": "en",
    "theme": "light",
    "motion": "system",
    "engine": "duckduckgo",
}


def page(**changes):
    opts = {**OPTIONS, **changes}
    return start_page.StartPage("shop-01", opts, lambda _: None)


class FakePage:
    def __init__(self, url="about:blank", opener=None, closed=False):
        self.url = url
        self._opener = opener
        self.closed = closed
        self.goto_calls = []
        self.focus_calls = []
        self.front = 0

    async def opener(self):
        return self._opener

    def is_closed(self):
        return self.closed

    async def goto(self, url, **_):
        self.goto_calls.append(url)
        self.url = url

    async def focus(self, selector):
        self.focus_calls.append(selector)

    async def bring_to_front(self):
        self.front += 1


class FakeContext:
    def __init__(self, pages=None):
        self.pages = list(pages or [])
        self.handlers = []

    def on(self, event, handler):
        if event == "page":
            self.handlers.append(handler)

    async def new_page(self):
        page = FakePage()
        self.pages.append(page)
        return page


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def no_start_page_settle(monkeypatch):
    monkeypatch.setattr(start_page, "SETTLE", 0)


def test_url_is_loopback_and_has_its_own_path():
    sp = page()
    assert sp.url(4321) == "http://127.0.0.1:4321/__cloutfox/start"
    assert start_page.is_start_url(sp.url(4321))
    assert not start_page.is_start_url("https://example.com/__cloutfox/start")
    assert not start_page.is_start_url("http://127.0.0.1:4321/index.html")


def test_renders_both_languages_and_engines():
    en = page()
    html = en.html()
    assert '<html lang="en" data-theme="light" data-motion="system">' in html
    assert "<title>CloutFox · shop-01</title>" in html
    assert 'formaction="https://duckduckgo.com/"' in html
    assert 'formaction="https://www.google.com/search"' in html
    assert "DuckDuckGo" in html and "Google" in html
    assert "Enter: DuckDuckGo" in html
    assert "search_page" not in html
    assert "start_page" not in html
    assert "{" not in html and "}" not in html

    ru = page(lang="ru", theme="dark", engine="google")
    html = ru.html()
    assert '<html lang="ru" data-theme="dark"' in html
    assert "Поиск" in html
    assert "Enter: Google" in html
    assert (
        'class="engine is-default" type="submit" formaction="https://www.google.com/search"' in html
    )


def test_escapes_the_profile_name():
    sp = page()
    sp.profile = 'a & <b> "c"'
    html = sp.html()
    assert "<title>CloutFox · a &amp; &lt;b&gt; &quot;c&quot;</title>" in html
    assert 'title="a &amp; &lt;b&gt; &quot;c&quot;"' in html
    assert "<b>" not in html


def test_page_css_uses_tokens_and_no_hex_values():
    sp = page()
    css = sp.css()
    assert "#" not in css
    assert "var(--t-bg)" in css
    assert "var(--font-display)" in css
    assert "var(--t-hard)" in css
    tokens = sp.tokens()
    assert ":root" in tokens and "--t-bg" in tokens
    assert ":root[data-theme=dark]" in tokens


def test_fonts_and_icon_are_served_from_the_app_assets():
    sp = page()
    assert (sp.font("InterTight-Black.ttf") or b"").startswith(b"\x00\x01\x00\x00")
    assert sp.font("nope.ttf") is None
    assert sp.icon().startswith(b"\x89PNG")


def test_from_options_respects_the_switch_and_reports_broken_assets(monkeypatch):
    said = []
    assert start_page.from_options({"enabled": False}, "p", said.append) is None
    assert said == []
    monkeypatch.setattr(start_page, "UI", pathlib.Path("/missing"))
    assert start_page.from_options(OPTIONS, "p", said.append) is None
    assert said and "Start page skipped" in said[0]


def test_mark_keeps_a_page_away_from_the_start_page():
    fake = FakePage()
    assert not start_page.is_marked(fake)
    start_page.mark(fake)
    assert start_page.is_marked(fake)


def test_open_first_uses_the_blank_tab_and_focuses_the_field():
    existing = FakePage()
    ctx = FakeContext([existing])
    sp = page()
    run(sp.open_first(ctx, 5000))
    assert existing.goto_calls == [sp.url(5000)]
    assert existing.focus_calls == ["input#q"]
    assert existing.front == 1


def test_open_first_creates_a_tab_when_there_is_none():
    ctx = FakeContext()
    sp = page()
    run(sp.open_first(ctx, 5000))
    assert len(ctx.pages) == 1
    assert ctx.pages[0].goto_calls == [sp.url(5000)]


@pytest.mark.parametrize(
    "url",
    [
        "about:blank",
        "about:newtab",
        "chrome://newtab",
        "chrome://newtab/",
        "chrome://new-tab-page-third-party/",
    ],
)
def test_new_tabs_open_the_page(url):
    sp = page()
    fake = FakePage(url)
    run(sp._open_if_blank(fake, sp.url(5000)))
    assert fake.goto_calls == [sp.url(5000)]


@pytest.mark.parametrize(
    "fake",
    [
        FakePage("https://example.com/"),
        FakePage("about:blank", opener=object()),
        FakePage("about:blank", closed=True),
    ],
)
def test_other_pages_stay_alone(fake):
    sp = page()
    run(sp._open_if_blank(fake, sp.url(5000)))
    assert fake.goto_calls == []


def test_marked_pages_stay_blank():
    sp = page()
    fake = FakePage("about:blank")
    start_page.mark(fake)
    run(sp._open_if_blank(fake, sp.url(5000)))
    assert fake.goto_calls == []


def test_watch_listens_for_new_pages():
    sp = page()
    ctx = FakeContext()

    async def scenario():
        sp.watch(ctx, 5000)
        fake = FakePage("about:blank")
        ctx.handlers[0](fake)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return fake

    fake = run(scenario())
    assert fake.goto_calls == [sp.url(5000)]
    assert fake.focus_calls == ["input#q"]


def test_scan_catches_a_page_the_event_missed(monkeypatch):
    monkeypatch.setattr(start_page, "SCAN_SECONDS", 0.01)
    sp = page()
    ctx = FakeContext()
    fake = FakePage("about:blank")

    async def scenario():
        sp.watch(ctx, 5000)
        ctx.pages.append(fake)
        for _ in range(5):
            await asyncio.sleep(0.01)

    run(scenario())
    assert fake.goto_calls == [sp.url(5000)]
    assert fake.focus_calls == ["input#q"]


def test_start_page_is_not_restored_as_a_tab(tmp_path):
    urls = [
        "https://example.com/",
        "http://127.0.0.1:5000/__cloutfox/start",
        "http://127.0.0.1:5000/__cloutfox/start.css",
    ]
    assert session.save(str(tmp_path), urls) is True
    assert session.load(str(tmp_path)) == ["https://example.com/"]


def test_control_server_serves_the_page_without_the_token():
    sp = page()
    app = build_app(PageController(FakeContext([FakePage()])), "secret", start_page=sp)

    async def scenario():
        async with TestClient(TestServer(app)) as client:
            r = await client.get("/__cloutfox/start")
            assert r.status == 200
            assert r.headers["Cache-Control"] == "no-store"
            assert r.headers["Referrer-Policy"] == "no-referrer"
            assert "form-action https://duckduckgo.com" in r.headers["Content-Security-Policy"]
            assert "style-src 'self'" in r.headers["Content-Security-Policy"]
            assert "CloutFox · shop-01" in await r.text()

            css = await client.get("/__cloutfox/start.css")
            assert css.status == 200 and "var(--t-bg)" in await css.text()
            tokens = await client.get("/__cloutfox/tokens.css")
            assert tokens.status == 200 and "--t-bg" in await tokens.text()
            icon = await client.get("/__cloutfox/icon.png")
            assert icon.status == 200 and icon.content_type == "image/png"
            font = await client.get("/__cloutfox/fonts/InterTight-Black.ttf")
            assert font.status == 200 and font.content_type == "font/ttf"
            assert (await client.get("/__cloutfox/fonts/nope.ttf")).status == 404

            action = await client.post("/action", json={"action": "tabs"})
            assert action.status == 401
            shutdown = await client.post("/shutdown")
            assert shutdown.status == 401

    run(scenario())


def test_control_server_refuses_a_foreign_host():
    sp = page()
    app = build_app(PageController(FakeContext([FakePage()])), "secret", start_page=sp)

    async def scenario():
        async with TestClient(TestServer(app)) as client:
            r = await client.get("/__cloutfox/start", headers={"Host": "evil.example"})
            assert r.status == 403
            r = await client.get("/__cloutfox/start")
            assert r.status == 200

    run(scenario())


def test_no_page_routes_without_a_start_page():
    app = build_app(PageController(FakeContext([FakePage()])), "secret")

    async def scenario():
        async with TestClient(TestServer(app)) as client:
            assert (await client.get("/__cloutfox/start")).status == 404
            assert (await client.post("/action", json={"action": "tabs"})).status == 401

    run(scenario())
