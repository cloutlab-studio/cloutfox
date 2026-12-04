import json
import os
import pathlib
import stat
import subprocess

import pytest

from src.services import mcp_connect

URL = "http://127.0.0.1:8000/mcp"
API = "http://127.0.0.1:8000"


def _home(tmp_path: pathlib.Path) -> pathlib.Path:
    for name in (
        ".cursor",
        ".codex",
        ".gemini",
        ".qwen",
        ".cline/data/settings",
        ".kiro/settings",
        ".config/devin",
        ".config/amp",
        ".config/Claude",
    ):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


class Done:
    def __init__(self, code: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = code
        self.stdout = stdout
        self.stderr = stderr


def test_info_reports_files_commands_and_manual_clients(tmp_path):
    home = _home(tmp_path)
    info = mcp_connect.info(
        home=home,
        which=lambda name: f"/usr/bin/{name}" if name in ("claude", "opencode") else None,
    )
    assert info["cursor"]["available"] is True
    assert info["cursor"]["kind"] == "file"
    assert info["cursor"]["target"].endswith("mcp.json")
    assert info["codex"]["target"].replace("\\", "/").endswith(".codex/config.toml")
    assert info["claude-code"]["available"] is True
    assert info["opencode"]["available"] is True
    assert info["kilo"]["available"] is False
    assert info["zed"] == {"available": False, "kind": "manual", "target": ""}


def test_connect_cursor_writes_the_entry_and_keeps_a_backup(tmp_path):
    home = _home(tmp_path)
    seen = mcp_connect.connect("cursor", URL, API, "tok", home=home)
    assert seen == {"ok": True, "name": "Cursor", "action": "added"}
    path = home / ".cursor/mcp.json"
    data = json.loads(path.read_text())
    assert data["mcpServers"]["cloutfox"]["url"] == URL
    assert data["mcpServers"]["cloutfox"]["headers"]["Authorization"] == "Bearer tok"
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600

    changed = mcp_connect.connect("cursor", URL, API, "tok2", home=home)
    assert changed == {"ok": True, "name": "Cursor", "action": "updated"}
    backup = path.with_name(path.name + ".cloutfox.bak")
    assert "Bearer tok" in backup.read_text()
    assert "Bearer tok2" in path.read_text()


def test_connect_preserves_other_json_keys(tmp_path):
    home = _home(tmp_path)
    path = home / ".cursor/mcp.json"
    path.write_text('{"mcpServers": {"other": {"url": "x"}}, "theme": "dark"}')
    mcp_connect.connect("cursor", URL, API, None, home=home)
    data = json.loads(path.read_text())
    assert data["theme"] == "dark"
    assert data["mcpServers"]["other"]["url"] == "x"
    assert "headers" not in data["mcpServers"]["cloutfox"]


def test_connect_refuses_broken_json_and_leaves_it_alone(tmp_path):
    home = _home(tmp_path)
    path = home / ".cursor/mcp.json"
    path.write_text("{ broken")
    result = mcp_connect.connect("cursor", URL, API, "tok", home=home)
    assert result["ok"] is False
    assert "not valid JSON" in result["error"]
    assert path.read_text() == "{ broken"


def test_connect_creates_codex_config_and_keeps_custom_options(tmp_path):
    home = _home(tmp_path)
    path = home / ".codex/config.toml"
    path.write_text(
        "# keep this\n"
        '[mcp_servers.other]\nurl = "http://other"\n\n'
        "[mcp_servers.cloutfox]\n"
        'url = "http://old"\n'
        "enabled = false\n"
        'http_headers = { Authorization = "Bearer old" }\n'
    )
    tomllib = pytest.importorskip("tomllib")
    result = mcp_connect.connect("codex", URL, API, "tok", home=home)
    assert result == {"ok": True, "name": "Codex", "action": "updated"}
    text = path.read_text()
    assert "# keep this" in text
    data = tomllib.loads(text)
    assert data["mcp_servers"]["other"]["url"] == "http://other"
    entry = data["mcp_servers"]["cloutfox"]
    assert entry["url"] == URL
    assert entry["enabled"] is False
    assert entry["http_headers"]["Authorization"] == "Bearer tok"


def test_connect_codex_refuses_a_subtable(tmp_path):
    home = _home(tmp_path)
    path = home / ".codex/config.toml"
    path.write_text(
        '[mcp_servers.cloutfox]\nurl = "x"\n'
        "[mcp_servers.cloutfox.http_headers]\n"
        'Authorization = "x"\n'
    )
    before = path.read_text()
    result = mcp_connect.connect("codex", URL, API, "tok", home=home)
    assert result["ok"] is False
    assert "subtable" in result["error"]
    assert path.read_text() == before


def test_connect_codex_without_token_removes_the_header(tmp_path):
    home = _home(tmp_path)
    path = home / ".codex/config.toml"
    path.write_text(
        '[mcp_servers.cloutfox]\nurl = "http://old"\n'
        'http_headers = { Authorization = "Bearer old" }\n'
    )
    result = mcp_connect.connect("codex", URL, API, None, home=home)
    assert result["ok"] is True
    assert "http_headers" not in path.read_text()


def test_connect_refuses_symlinks_and_paths_outside_home(tmp_path):
    if os.name == "nt":
        pytest.skip("symlinks need special rights on Windows")
    home = _home(tmp_path)
    real = home / "real.json"
    real.write_text("{}")
    (home / ".qwen/settings.json").symlink_to(real)
    result = mcp_connect.connect("qwen", URL, API, "tok", home=home)
    assert result["ok"] is False
    assert "symlink" in result["error"]

    outside = tmp_path.parent / "cloutfox-outside"
    outside.mkdir(exist_ok=True)
    (home / ".kiro/settings").rmdir()
    (home / ".kiro/settings").symlink_to(outside)
    result = mcp_connect.connect("kiro", URL, API, "tok", home=home)
    assert result["ok"] is False
    assert "outside" in result["error"]


def test_connect_runs_the_client_command_and_masks_the_token(tmp_path):
    home = _home(tmp_path)
    calls = []

    def runner(argv, **kwargs):
        calls.append((argv, kwargs))
        return Done(0, "Added cloutfox", "")

    result = mcp_connect.connect(
        "opencode",
        URL,
        API,
        "super-secret-token",
        home=home,
        which=lambda name: f"/fake/{name}",
        runner=runner,
    )
    assert result["ok"] is True
    argv, kwargs = calls[0]
    assert argv[0] == "/fake/opencode"
    assert "--global" in argv
    assert URL in argv
    assert "Authorization=Bearer super-secret-token" in argv
    assert kwargs["timeout"] == 60

    def failing(argv, **kwargs):
        return Done(1, "", "rejected super-secret-token")

    failed = mcp_connect.connect(
        "opencode",
        URL,
        API,
        "super-secret-token",
        home=home,
        which=lambda name: f"/fake/{name}",
        runner=failing,
    )
    assert failed["ok"] is False
    assert "super-secret-token" not in failed["error"]
    assert "<token>" in failed["error"]


def test_connect_reports_a_missing_cli_and_a_timeout(tmp_path):
    home = _home(tmp_path)
    missing = mcp_connect.connect(
        "claude-code",
        URL,
        API,
        None,
        home=home,
        which=lambda name: None,
    )
    assert missing["ok"] is False
    assert "not found" in missing["error"]

    def timeout(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 60)

    result = mcp_connect.connect(
        "claude-code",
        URL,
        API,
        None,
        home=home,
        which=lambda name: "/fake/claude",
        runner=timeout,
    )
    assert result["ok"] is False
    assert "timed out" in result["error"]


def test_manual_and_unknown_clients_are_refused(tmp_path):
    home = _home(tmp_path)
    assert mcp_connect.connect("zed", URL, API, None, home=home)["ok"] is False
    assert mcp_connect.connect("nope", URL, API, None, home=home)["ok"] is False


def test_vscode_connect_creates_the_copilot_folder(tmp_path):
    home = tmp_path
    (home / ".config/Code").mkdir(parents=True)
    (home / ".vscode").mkdir()
    info = mcp_connect.info(home=home, which=lambda name: None)
    assert info["vscode"]["available"] is True
    result = mcp_connect.connect("vscode", URL, API, "tok", home=home)
    assert result["ok"] is True
    path = home / ".copilot/mcp-config.json"
    data = json.loads(path.read_text())
    assert data["mcpServers"]["cloutfox"]["type"] == "http"
    assert data["mcpServers"]["cloutfox"]["tools"] == ["*"]
