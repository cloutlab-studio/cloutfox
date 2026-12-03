"""The fingerprint check: probing a running browser and judging what it presents."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.core.container import Container
from src.services.browser import launcher as launcher_mod
from src.services.browser import probe
from src.services.browser.control import PageController
from src.services.proxy.geo_check import GeoCheckResult, GeoWarning

WINDOWS = {
    "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:135.0) Gecko/20100101 Firefox/135.0",
    "platform": "Win32",
    "webdriver": False,
    "language": "de-DE",
    "cores": 8,
    "timezone": "Europe/Berlin",
    "screen": [1920, 1080, 1920, 1040],
    "inner": [1280, 800],
    "dpr": 1,
    "webgl": {"vendor": "Google Inc. (Intel)", "renderer": "ANGLE (Intel, UHD 620 Direct3D11)"},
    "fonts": {"Segoe UI": True, "Consolas": True, "Helvetica Neue": False, "Menlo": False},
}


def _geo(timezone="Europe/Berlin", country="DE", warnings=()):
    return GeoCheckResult(
        exit_ip="203.0.113.10",
        country=country,
        auto_timezone=timezone,
        suggested_locale="de-DE",
        timezone=timezone,
        timezone_pinned=False,
        locale=None,
        locale_pinned=False,
        sources=[],
        warnings=list(warnings),
    )


def _by_check(result):
    return {i["check"]: i["status"] for i in result["items"] if i["check"] != "exit_ip"}


def test_a_consistent_windows_browser_passes():
    result = probe.assess(WINDOWS, "windows", "camoufox", _geo())
    assert result["status"] == "ok", result
    assert set(_by_check(result)) == {
        "webdriver",
        "user_agent",
        "platform",
        "engine",
        "fonts",
        "webgl",
        "screen",
        "cores",
        "timezone",
        "language",
    }


@pytest.mark.parametrize(
    ("change", "check", "status"),
    [
        ({"webdriver": True}, "webdriver", "fail"),
        ({"platform": "Linux x86_64"}, "platform", "fail"),
        (
            {"ua": WINDOWS["ua"].replace("Windows NT 10.0; Win64; x64", "X11; Linux x86_64")},
            "user_agent",
            "fail",
        ),
        ({"ua": WINDOWS["ua"] + " Chrome/131.0"}, "engine", "fail"),
        ({"fonts": {"Segoe UI": True, "Cantarell": True}}, "fonts", "fail"),
        ({"fonts": {}}, "fonts", "warn"),
        ({"webgl": {"renderer": "Mesa Intel(R) UHD Graphics 620"}}, "webgl", "fail"),
        ({"webgl": {"renderer": "llvmpipe (LLVM 17.0.6, 256 bits)"}}, "webgl", "warn"),
        ({"webgl": None}, "webgl", "warn"),
        ({"inner": [2560, 1400]}, "screen", "warn"),
        ({"timezone": "Europe/Moscow"}, "timezone", "fail"),
        ({"language": "en-US"}, "language", "warn"),
    ],
)
def test_contradictions(change, check, status):
    result = probe.assess({**WINDOWS, **change}, "windows", "camoufox", _geo())
    assert _by_check(result)[check] == status
    assert result["status"] == status


def test_equal_offsets_count_as_the_same_timezone():
    result = probe.assess({**WINDOWS, "timezone": "Europe/Paris"}, "windows", "camoufox", _geo())
    assert _by_check(result)["timezone"] == "ok"


def test_geo_warnings_and_missing_exit():
    hosting = GeoWarning("hosting", {"source": "ipinfo"})
    result = probe.assess(WINDOWS, "windows", "camoufox", _geo(warnings=[hosting]))
    exits = [i for i in result["items"] if i["check"] == "exit_ip"]
    assert [i["status"] for i in exits] == ["warn", "warn"] and result["status"] == "warn"
    no_exit = _geo()
    no_exit.exit_ip, no_exit.error = None, "timed out"
    result = probe.assess(WINDOWS, "windows", "camoufox", no_exit)
    assert "timezone" not in _by_check(result) and result["status"] == "warn"
    assert "timezone" not in _by_check(probe.assess(WINDOWS, "windows", "camoufox"))


def test_the_probe_script_lists_every_signature_font():
    script = probe.script()
    assert "FONTS" not in script
    for names in probe.SIGNATURE_FONTS.values():
        for font in names:
            assert f'"{font}"' in script


class _Tab:
    def __init__(self):
        self.closed = False

    async def evaluate(self, script):
        return {"ua": "x", "script": len(script)}

    async def close(self):
        self.closed = True

    def is_closed(self):
        return self.closed


class _Context:
    def __init__(self):
        self.pages = [_Tab()]

    async def new_page(self):
        tab = _Tab()
        self.pages.append(tab)
        return tab


def test_probe_runs_in_a_background_tab_and_keeps_the_active_one():
    context = _Context()
    c = PageController(context)
    first = context.pages[0]
    out = asyncio.run(c.dispatch("probe", {}))
    assert out["probe"]["ua"] == "x"
    assert context.pages[1].closed and c._current is first


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(launcher_mod, "spawn_browser", lambda p, d=None, **kw: _Proc())
    monkeypatch.setattr(launcher_mod, "wait_for_exit", lambda *a: None)
    monkeypatch.setattr(launcher_mod, "terminate", lambda *a, **k: None)
    container = Container()
    bl = container.browser_launcher

    def fake_monitor(proc, name, log, on_ready, notify_stopped, result):
        bl._controls[name] = (1, "t")
        result.settle(True)

    monkeypatch.setattr(bl, "_monitor_process", fake_monitor)
    monkeypatch.setattr(bl, "_call_control", lambda *a: {"probe": WINDOWS})
    monkeypatch.setattr(probe, "_geo_for", lambda bl, profile: _geo(timezone="Asia/Tokyo"))
    yield TestClient(create_app(container), base_url="http://127.0.0.1"), container
    bl._active_sessions.clear()


class _Proc:
    def poll(self):
        return None


def test_api_and_panel(client):
    from src.ui.bridge import Bridge

    http, container = client
    http.post("/api/v1/profiles", json={"name": "a", "os_type": "windows"})
    assert http.get("/api/v1/browser/a/fingerprint-check").status_code == 409
    http.post("/api/v1/browser/a/launch")
    out = http.get("/api/v1/browser/a/fingerprint-check").json()
    assert out["status"] == "fail" and out["probe"]["platform"] == "Win32"
    assert {i["check"]: i["status"] for i in out["items"]}["timezone"] == "fail"
    assert http.get("/api/v1/browser/a/fingerprint-check?geo=false").json()["status"] == "ok"

    bridge = Bridge(container, lambda: None)
    panel = bridge.fingerprint_check("a")
    assert panel["status"] == "fail" and "probe" not in panel
    assert bridge.fingerprint_test_page("a", "nope")["error"]


def _camoufox_fetched() -> bool:
    try:
        from camoufox.pkgman import installed_verstr

        return bool(installed_verstr())
    except Exception:
        return False


@pytest.mark.skipif(not _camoufox_fetched(), reason="Camoufox not fetched")
def test_real_camoufox_presents_a_consistent_device(tmp_path):
    from camoufox.async_api import AsyncCamoufox

    from src.services.browser.fingerprint import load_or_create

    async def main() -> dict:
        fingerprint = load_or_create(str(tmp_path), "windows")
        async with AsyncCamoufox(
            headless=True,
            os="windows",
            fingerprint=fingerprint,
            persistent_context=True,
            user_data_dir=str(tmp_path),
        ) as context:
            if not context.pages:
                await context.new_page()
            controller = PageController(context)
            found = (await controller.dispatch("probe", {}))["probe"]
            assert len(context.pages) == 1
            return found

    found = asyncio.run(asyncio.wait_for(main(), 120))
    result = probe.assess(found, "windows", "camoufox")
    assert result["status"] == "ok", result["items"]
    assert probe.assess(found, "linux", "camoufox")["status"] == "fail"
