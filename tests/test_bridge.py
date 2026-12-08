"""The panel's bridge: what the page can read and change."""

import json
import time

import pytest

from src.core.container import Container
from src.services.browser import launcher as launcher_mod
from src.ui.bridge import Bridge
from src.ui.push import Pump


class FakeProc:
    def poll(self):
        return None


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(launcher_mod, "spawn_browser", lambda p, d=None, **kw: FakeProc())
    monkeypatch.setattr(launcher_mod, "wait_for_exit", lambda *a: None)
    monkeypatch.setattr(launcher_mod, "terminate", lambda *a, **k: None)
    started = []
    b = Bridge(Container(), lambda: started.append(True))
    b._started = started
    yield b
    b._c.browser_launcher._active_sessions.clear()


def test_start_opens_once_and_starts_the_api(bridge):
    assert bridge.boot()["locked"] is False
    assert bridge.start() == {}
    assert bridge.start() == {}
    assert bridge._started == [True]


def test_start_checks_updates_even_when_the_day_is_not_over(bridge, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "_update_tick", lambda *a, **k: calls.append((a, k)))
    bridge.start()
    assert calls == [((), {"force": True})]


def test_snapshot_never_carries_credentials_or_the_rotate_link(bridge):
    bridge.start()
    form = {
        "name": "fb-01",
        "proxy": "socks5://user:secret@192.0.2.10:1080",
        "proxy_rotate_url": "https://provider.example/change?key=topsecret",
        "tags": "fb, us",
    }
    assert bridge.profile_save(None, form) is None
    snap = bridge.snapshot()
    text = json.dumps(snap)
    assert "secret" not in text and "topsecret" not in text
    row = snap["profiles"][0]
    assert row["proxy"] == "192.0.2.10:1080" and row["scheme"] == "socks5"
    assert row["rotate"] is True and row["tags"] == ["fb", "us"]
    # The editor gets the full values; the rest of the page never does.
    detail = bridge.profile_detail("fb-01")
    assert detail["proxy"] == form["proxy"]
    assert detail["proxy_rotate_url"] == form["proxy_rotate_url"]


def test_profile_save_reports_the_field_that_is_wrong(bridge):
    bridge.start()
    assert bridge.profile_save(None, {"name": "../x"})["field"] == "name"
    assert bridge.profile_save(None, {"name": "ok", "proxy": "not a proxy"})["field"] == "proxy"
    assert bridge.profile_save(None, {"name": "ok", "timezone": "Mars/Base"})["field"] == "geo"
    assert bridge.profile_save(None, {"name": "ok", "start_urls": "ftp://x"})["field"] == "extra"
    assert bridge.profile_save(None, {"name": "ok"}) is None
    assert bridge.profile_save(None, {"name": "ok"})["field"] == "name"  # exists


def test_delete_skips_running_profiles(bridge):
    bridge.start()
    for name in ("a", "b"):
        bridge.profile_save(None, {"name": name})
    bl = bridge._c.browser_launcher
    bl._active_sessions["a"] = FakeProc()
    assert bridge.profile_delete(["a", "b"]) == {"deleted": 1, "skipped": 1}
    assert [p["name"] for p in bridge.snapshot()["profiles"]] == ["a"]


def test_settings_update_checks_keys_and_types(bridge):
    assert "error" in bridge.settings_update({"backup_dir": "/tmp"})
    assert "error" in bridge.settings_update({"sound": "yes"})
    assert "error" in bridge.settings_update({"sound_volume": True})
    assert "error" in bridge.settings_update({"motion": "wild"})
    assert "error" in bridge.settings_update({"theme": "sepia"})
    assert "error" in bridge.settings_update({"theme": 1})
    assert "error" in bridge.settings_update({"search_engine": "bing"})
    assert "error" in bridge.settings_update({"search_page": "yes"})
    s = bridge.settings_update({"search_page": False, "search_engine": "google"})
    assert s["search_page"] is False and s["search_engine"] == "google"
    s = bridge.settings_update(
        {"sound": False, "sound_volume": 250, "warmup_sites": ["bbc.com", "not a site"]}
    )
    assert s["sound"] is False and s["sound_volume"] == 100
    assert s["warmup_sites"] == ["bbc.com"]
    assert bridge.settings_update({"theme": "dark"})["theme"] == "dark"


def test_language_switch_is_saved(bridge):
    result = bridge.set_language("en")
    assert result["language"] == "en" and result["strings"]["launch"] == "Launch"
    assert bridge._c.settings.current.language == "en"
    bridge.set_language("ru")


def test_open_external_takes_only_web_links(bridge, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    assert "error" in bridge.open_external("file:///etc/passwd")
    assert bridge.open_external("https://example.com") == {}
    assert opened == ["https://example.com"]


def test_pump_sends_escaped_data(bridge):
    bridge.start()
    sent = []
    pump = Pump(bridge._c, sent.append)
    pump.log({"id": 1, "at": "00:00:00", "text": "</script><img src=x onerror=alert(1)>"})
    pump.changed()
    pump.tick()
    assert len(sent) == 2
    payload = sent[0].split("push(", 1)[1].rsplit(")", 1)[0]
    assert json.loads(payload)["lines"][0]["text"].startswith("</script>")
    assert json.loads(sent[1].split("push(", 1)[1].rsplit(")", 1)[0]) == {"type": "changed"}
    pump.tick()
    assert len(sent) == 2  # nothing new, nothing sent


def test_panel_ready_is_the_liveness_signal(bridge, monkeypatch):
    assert bridge._panel_alive() is False
    bridge.panel_ready({"heap_used": 10, "device_pixel_ratio": 2, "secret": "x"})
    assert bridge._panel_alive() is True
    # Only known short scalars are kept: the page is not trusted with the shape.
    assert bridge._panel_last() == {"heap_used": 10, "device_pixel_ratio": 2}
    assert bridge.boot()["panel_restarts"] == 0

    later = time.monotonic() + 10_000
    monkeypatch.setattr(time, "monotonic", lambda: later)
    assert bridge._panel_alive() is False


def test_update_check_says_what_github_has(bridge, monkeypatch):
    from src.services import updates

    monkeypatch.setattr(
        updates,
        "latest",
        lambda: updates.Release(
            "99.0.0", "https://github.com/cloutlab-studio/cloutfox/releases/tag/v99.0.0"
        ),
    )
    result = bridge.update_check()
    assert result["available"] is True
    assert result["latest"] == "99.0.0"
    assert result["url"].endswith("v99.0.0")
    assert "99.0.0" in result["message"]

    monkeypatch.setattr(
        updates,
        "latest",
        lambda: updates.Release(
            "0.0.1", "https://github.com/cloutlab-studio/cloutfox/releases/tag/v0.0.1"
        ),
    )
    assert bridge.update_check()["available"] is False

    def offline():
        raise updates.UpdateError("Network is unreachable")

    monkeypatch.setattr(updates, "latest", offline)
    assert "Network is unreachable" in bridge.update_check()["error"]


def _available(bridge, monkeypatch):
    from src.services import updates

    monkeypatch.setattr(
        updates,
        "latest",
        lambda: updates.Release(
            "99.0.0", "https://github.com/cloutlab-studio/cloutfox/releases/tag/v99.0.0"
        ),
    )
    bridge.update_check()
    quits = []
    monkeypatch.setattr(bridge, "_quit_soon", lambda: quits.append(True))
    return updates, quits


def test_update_install_closes_the_app_only_when_installed(bridge, monkeypatch, tmp_path):
    updates, quits = _available(bridge, monkeypatch)
    target = updates.Plan("inno", "CloutFox-99.0.0-setup-x64.exe", str(tmp_path), "user")
    monkeypatch.setattr(updates, "plan", lambda version: target)

    def download(t, r, say, progress=None):
        if progress:
            progress(50, 100)
        return tmp_path / t.asset

    monkeypatch.setattr(updates, "download", download)
    installed = []
    monkeypatch.setattr(updates, "install", lambda t, f, pid, say: installed.append((t, pid)))
    result = bridge.update_install()
    assert result["kind"] == "inno" and installed and quits == [True]
    state = bridge.update_state()
    assert state["stage"] == "restarting"
    assert state["version"] == "99.0.0"
    assert state["percent"] == 100

    def refuse(*a, **k):
        raise updates.UpdateError("the password prompt was closed")

    monkeypatch.setattr(updates, "install", refuse)
    assert "password prompt" in bridge.update_install()["error"]
    assert quits == [True]
    assert bridge.update_state()["stage"] == "error"
    assert "password prompt" in bridge.update_state()["error"]


def test_update_install_without_an_installer_points_to_the_page(bridge, monkeypatch):
    updates, quits = _available(bridge, monkeypatch)
    monkeypatch.setattr(updates, "plan", lambda version: None)
    assert "v99.0.0" in bridge.update_install()["error"]
    assert quits == []
    assert bridge.update_state()["stage"] == "error"
    assert "v99.0.0" in bridge.update_state()["error"]


def test_update_state_starts_idle(bridge):
    assert bridge.update_state() == {
        "stage": "idle",
        "version": "",
        "percent": 0,
        "done": 0,
        "total": 0,
        "message": "",
        "error": "",
    }


def test_auto_update_check_runs_when_due(bridge, monkeypatch):
    from src.services import updates

    release = updates.Release(
        "99.0.0", "https://github.com/cloutlab-studio/cloutfox/releases/tag/v99.0.0"
    )
    monkeypatch.setattr(updates, "latest", lambda: release)
    bridge._c.settings.update(auto_update_check=True, update_asked=True, last_update_check="")
    bridge._update_tick(force=True)
    deadline = time.monotonic() + 2
    while bridge._update is None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert bridge._update is not None
    assert bridge._update["available"] is True


def test_enabling_auto_updates_starts_a_check(bridge, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "_update_tick", lambda *a, **k: calls.append(True))
    bridge.settings_update({"auto_update_check": True, "update_asked": True})
    assert calls == [True]


def test_snapshot_says_when_a_newer_version_is_on_disk(bridge, monkeypatch, tmp_path):
    from src.services import updates

    (tmp_path / "src" / "api").mkdir(parents=True)
    (tmp_path / "src" / "api" / "app.py").write_text('VERSION = "99.0.0"\n')
    monkeypatch.setattr(updates, "APP", tmp_path)
    bridge.start()
    assert bridge.snapshot()["installed"] == "99.0.0"
    (tmp_path / "src" / "api" / "app.py").write_text('VERSION = "0.0.1"\n')
    bridge._disk_stamp = None
    assert bridge.snapshot()["installed"] is None


def test_restart_starts_a_helper_then_closes(bridge, monkeypatch):
    from src.services import updates

    spawned, quits = [], []
    monkeypatch.setattr(updates, "spawn_detached", spawned.append)
    monkeypatch.setattr(bridge, "_quit_soon", lambda: quits.append(True))
    assert "message" in bridge.restart_app()
    assert spawned and quits == [True]


def test_mcp_where_is_translated(bridge, monkeypatch):
    from src.core import strings

    monkeypatch.setattr(strings, "_ACTIVE", strings._ACTIVE)
    strings.set_language("ru")
    configs = {c["id"]: c for c in bridge.mcp_info(False)["configs"]}
    assert configs["claude-code"]["where"] == strings.get_string("mcp_where_terminal")
    assert configs["cursor"]["where"].endswith("mcp.json")


def test_mcp_info_has_the_main_group_and_connect_targets(bridge):
    info = bridge.mcp_info(False)
    configs = {c["id"]: c for c in info["configs"]}
    assert [c["id"] for c in info["configs"] if c["group"] == "main"] == [
        "claude-code",
        "codex",
        "gemini",
        "opencode",
    ]
    assert configs["codex"]["note"] == "mcp_note_codex"
    assert configs["cursor"]["connect"]["kind"] == "file"
    assert configs["zed"]["connect"]["kind"] == "manual"


def test_mcp_connect_delegates_and_logs_the_client_name(bridge, monkeypatch):
    from src.services import mcp_connect as service

    calls = []
    monkeypatch.setattr(
        service,
        "connect",
        lambda *args: calls.append(args) or {"ok": True, "name": "Cursor"},
    )
    logged = []
    monkeypatch.setattr(bridge, "_log", lambda message: logged.append(message))
    assert bridge.mcp_connect("cursor")["ok"] is True
    assert calls and calls[0][0] == "cursor"
    assert logged and "Cursor" in logged[0]


def test_open_downloads_opens_the_profile_folder(bridge, monkeypatch, tmp_path):
    from src.services.browser.control import files
    from src.ui import bridge as bridge_mod

    monkeypatch.setattr(files, "DOWNLOAD_DIR", str(tmp_path / "dl"))
    opened = []
    monkeypatch.setattr(bridge_mod.Bridge, "_open_folder", lambda self, f: opened.append(f) or {})
    assert bridge.open_downloads("shop-01") == {}
    assert opened == [tmp_path / "dl" / "shop-01"]
    assert "error" in bridge.open_downloads("../etc")
