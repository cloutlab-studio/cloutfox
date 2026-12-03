"""Cookies and localStorage of a running profile, and human checks in page replies."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.core.container import Container
from src.services.agent.activity import summarize
from src.services.browser import challenge, cookies
from src.services.browser import launcher as launcher_mod
from src.services.browser.control import ControlError, PageController, _origin

_COOKIE = {
    "name": "sid",
    "value": "secret-session",
    "domain": ".shop.example",
    "path": "/",
    "expires": 2_000_000_000,
    "httpOnly": True,
    "secure": True,
    "sameSite": "Lax",
}
_OTHER = {**_COOKIE, "name": "ad", "value": "x", "domain": "ads.example"}


class FakeProc:
    def poll(self):
        return None


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(launcher_mod, "spawn_browser", lambda p, d=None, **kw: FakeProc())
    monkeypatch.setattr(launcher_mod, "wait_for_exit", lambda *a: None)
    monkeypatch.setattr(launcher_mod, "terminate", lambda *a, **k: None)
    container = Container()
    bl = container.browser_launcher

    def fake_monitor(proc, name, log, on_ready, notify_stopped, result):
        bl._controls[name] = (1, "t")
        result.settle(True)

    monkeypatch.setattr(bl, "_monitor_process", fake_monitor)
    calls = []

    def fake_call(port, token, action, params, timeout):
        calls.append((action, params))
        if action == "cookies":
            return {"cookies": [_COOKIE, _OTHER]}
        if action == "add_cookies":
            return {"imported": len(params["cookies"])}
        return {"ok": action}

    monkeypatch.setattr(bl, "_call_control", fake_call)
    client = TestClient(create_app(container), base_url="http://127.0.0.1")
    yield client, container, calls
    bl._active_sessions.clear()


def _cookie_tool_must_not_run(*args, **kwargs):
    raise AssertionError("a running profile's cookies must come from its browser")


def test_running_profile_cookies_come_from_its_browser(app, monkeypatch):
    client, container, calls = app
    monkeypatch.setattr(cookies, "_call_tool", _cookie_tool_must_not_run)
    client.post("/api/v1/profiles", json={"name": "a"})
    client.post("/api/v1/browser/a/launch")

    r = client.get("/api/v1/profiles/a/cookies")
    assert r.status_code == 200, r.text
    assert r.headers["X-Cookie-Count"] == "2"
    assert {c["name"] for c in r.json()} == {"sid", "ad"}

    r = client.get("/api/v1/profiles/a/cookies?format=netscape&domain=shop.example")
    assert r.headers["X-Cookie-Count"] == "1"
    assert "secret-session" in r.text and "ads.example" not in r.text

    netscape = ".shop.example\tTRUE\t/\tTRUE\t2000000000\tcart\t42\n"
    r = client.post("/api/v1/profiles/a/cookies", json={"content": netscape})
    assert r.json() == {"success": True, "imported": 1, "error": None}
    assert calls[-1][0] == "add_cookies"
    assert calls[-1][1]["cookies"][0]["name"] == "cart"

    r = client.post("/api/v1/profiles/a/cookies", json={"content": "not cookies"})
    assert r.json()["success"] is False


def test_stopped_profile_export_filters_by_domain(app, monkeypatch):
    client, container, calls = app
    monkeypatch.setattr(cookies, "_call_tool", lambda *a, **k: {"cookies": [_COOKIE, _OTHER]})
    client.post("/api/v1/profiles", json={"name": "a"})
    r = client.get("/api/v1/profiles/a/cookies?domain=ads.example")
    assert r.status_code == 200, r.text
    assert [c["name"] for c in r.json()] == ["ad"]
    assert calls == []


def test_storage_routes_forward_their_params(app):
    client, container, calls = app
    client.post("/api/v1/profiles", json={"name": "a"})
    client.post("/api/v1/browser/a/launch")
    base = "/api/v1/browser/a/page"
    assert client.get(f"{base}/storage?origin=https://shop.example").status_code == 200
    assert calls[-1] == ("storage", {"origin": "https://shop.example"})
    body = {"items": {"lang": "de"}, "remove": ["old"], "clear": False}
    assert client.post(f"{base}/storage", json=body).status_code == 200
    assert calls[-1] == ("set_storage", body)
    assert client.post(f"{base}/storage", json={"items": {"n": 1}}).status_code == 422


def test_cookie_and_storage_values_never_reach_the_activity_log():
    logged = summarize("add_cookies", {"cookies": [_COOKIE]})
    assert "secret-session" not in json.dumps(logged)
    logged = summarize("set_storage", {"items": {"token": "abc"}, "remove": [], "clear": True})
    assert logged == {"items": "<1 items>", "remove": "<0 items>", "clear": True}
    assert summarize("storage", {"origin": "https://a.example"}) == {"origin": "https://a.example"}


@pytest.mark.parametrize(
    ("url", "title", "frames", "expected"),
    [
        ("https://a.example/", "Just a moment...", [], "cloudflare"),
        ("https://a.example/", "Один момент…", [], "cloudflare"),
        ("https://a.example/?__cf_chl_rt_tk=x", "a.example", [], "cloudflare"),
        (
            "https://a.example/login",
            "Sign in",
            ["https://challenges.cloudflare.com/cdn-cgi/challenge-platform/h/b/turnstile/if/ov2/"],
            "turnstile",
        ),
        (
            "https://a.example/",
            "Shop",
            ["https://www.google.com/recaptcha/api2/anchor?ar=1&k=x&size=normal"],
            "recaptcha",
        ),
        (
            "https://a.example/",
            "Shop",
            ["https://www.google.com/recaptcha/api2/anchor?ar=1&k=x&size=invisible"],
            None,
        ),
        (
            "https://a.example/",
            "Shop",
            [
                "https://newassets.hcaptcha.com/captcha/v1/x/static/hcaptcha.html#frame=checkbox&id=1"
            ],
            "hcaptcha",
        ),
        (
            "https://a.example/",
            "Shop",
            ["https://newassets.hcaptcha.com/captcha/v1/x/hcaptcha.html#frame=checkbox-invisible"],
            None,
        ),
        (
            "https://a.example/",
            "Shop",
            ["https://geo.captcha-delivery.com/captcha/?x=1"],
            "datadome",
        ),
        ("https://a.example/", "Shop", ["https://client-api.arkoselabs.com/fc/gc/"], "arkose"),
        ("https://a.example/", "Shop", ["https://evil.example/challenges.cloudflare.com"], None),
        ("https://a.example/", "Shop", ["about:blank", ""], None),
        ("https://a.example/", "Moment of truth", [], None),
    ],
)
def test_challenge_detection(url, title, frames, expected):
    assert challenge.detect(url, title, frames) == expected


def test_origin():
    assert _origin("https://User:pw@Shop.Example:8443/a?b") == "https://shop.example:8443"
    assert _origin("about:blank") is None
    assert _origin("https://[::1") is None


class _Frame:
    def __init__(self, url):
        self.url = url


class _Page:
    def __init__(self, url, title="Shop", frames=(), storage=None):
        self.url = url
        self._title = title
        self.frames = [_Frame(url), *(_Frame(f) for f in frames)]
        self.storage = dict(storage or {})

    def is_closed(self):
        return False

    async def title(self):
        return self._title

    async def evaluate(self, script, arg=None):
        if arg is None:
            return dict(self.storage)
        items, remove, clear = arg
        if clear:
            self.storage.clear()
        for key in remove:
            self.storage.pop(key, None)
        self.storage.update(items)
        return len(self.storage)


class _Context:
    def __init__(self, pages):
        self.pages = pages
        self.added = []

    async def cookies(self):
        return [_COOKIE]

    async def add_cookies(self, items):
        self.added.extend(items)


def test_controller_cookies_storage_and_challenge():
    shop = _Page("https://shop.example/cart", storage={"cart": "[1]"})
    other = _Page("https://ads.example/", storage={"seen": "1"})
    blank = _Page("about:blank")
    check = _Page(
        "https://news.example/",
        "News",
        ["https://challenges.cloudflare.com/cdn-cgi/challenge-platform/turnstile/"],
    )
    context = _Context([other, blank, shop])
    c = PageController(context)

    async def main():
        assert (await c.dispatch("cookies", {}))["cookies"] == [_COOKIE]
        assert (await c.dispatch("add_cookies", {"cookies": [_COOKIE]}))["imported"] == 1
        with pytest.raises(ControlError):
            await c.dispatch("add_cookies", {"cookies": []})

        everything = (await c.dispatch("storage", {}))["origins"]
        assert everything == [
            {"origin": "https://ads.example", "local_storage": {"seen": "1"}},
            {"origin": "https://shop.example", "local_storage": {"cart": "[1]"}},
        ]
        one = await c.dispatch("storage", {"origin": "https://shop.example/any/path"})
        assert [o["origin"] for o in one["origins"]] == ["https://shop.example"]
        with pytest.raises(ControlError):
            await c.dispatch("storage", {"origin": "file:///etc"})

        changed = await c.dispatch(
            "set_storage", {"items": {"lang": "de"}, "remove": ["cart"], "clear": False}
        )
        assert changed["origin"] == "https://shop.example" and changed["keys"] == 1
        assert shop.storage == {"lang": "de"}
        with pytest.raises(ControlError):
            await c.dispatch("set_storage", {})

        assert "challenge" not in await c._describe(shop)
        described = await c._describe(check)
        assert (
            described["challenge"] == "turnstile" and "request_human" in described["challenge_hint"]
        )

        c._current = blank
        with pytest.raises(ControlError, match="no site"):
            await c.dispatch("set_storage", {"clear": True})

    asyncio.run(main())
    assert context.added == [_COOKIE]


@pytest.mark.skipif(
    not __import__("tests.test_agent_kit", fromlist=["x"])._camoufox_fetched(),
    reason="Camoufox not fetched",
)
def test_real_camoufox_keeps_imported_cookies_with_far_expiry(tmp_path):
    from camoufox.async_api import AsyncCamoufox

    async def main() -> list:
        async with AsyncCamoufox(
            headless=True, persistent_context=True, user_data_dir=str(tmp_path)
        ) as context:
            if not context.pages:
                await context.new_page()
            c = PageController(context)
            parsed = cookies.parse_cookies(".a.example\tTRUE\t/\tFALSE\t2147483647\tk\tv\n")
            await c.dispatch("add_cookies", {"cookies": parsed})
            return (await c.dispatch("cookies", {}))["cookies"]

    stored = asyncio.run(asyncio.wait_for(main(), 120))
    assert [c["name"] for c in stored] == ["k"]
