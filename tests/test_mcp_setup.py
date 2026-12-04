import json

import pytest
from fastapi.testclient import TestClient

from src.api import mcp_http
from src.services import mcp_setup

URL = "https://vps.example.com/mcp"


def _by_id(configs):
    return {c.id: c for c in configs}


def test_configs_without_token_have_no_auth():
    configs = _by_id(mcp_setup.build_configs(URL, None, local=False))
    assert set(configs) == {
        "claude-code",
        "codex",
        "gemini",
        "opencode",
        "cursor",
        "vscode",
        "claude-desktop",
        "cline",
        "roo",
        "kilo",
        "kiro",
        "zed",
        "windsurf",
        "qwen",
        "amp",
        "lmstudio",
    }
    assert configs["claude-code"].code == (
        f"claude mcp add --scope user --transport http cloutfox {URL}"
    )
    assert "headers" not in json.loads(configs["cursor"].code)["mcpServers"]["cloutfox"]
    assert "Authorization" not in configs["claude-desktop"].code
    assert "http_headers" not in configs["codex"].code


def test_configs_with_token_are_valid_json_and_carry_header():
    configs = _by_id(mcp_setup.build_configs(URL, "tok", local=False))
    assert '--header "Authorization: Bearer tok"' in configs["claude-code"].code
    cursor = json.loads(configs["cursor"].code)["mcpServers"]["cloutfox"]
    assert cursor == {"url": URL, "headers": {"Authorization": "Bearer tok"}}
    vscode = json.loads(configs["vscode"].code)["mcpServers"]["cloutfox"]
    assert vscode["type"] == "http"
    assert vscode["headers"]["Authorization"] == "Bearer tok"
    assert vscode["tools"] == ["*"]
    desktop = json.loads(configs["claude-desktop"].code)["mcpServers"]["cloutfox"]
    assert desktop["command"] == "npx" and URL in desktop["args"]
    assert desktop["env"]["CLOUTFOX_AUTH"] == "Bearer tok"


def test_main_group_is_claude_codex_gemini_and_opencode():
    configs = mcp_setup.build_configs(URL, "tok", local=False)
    main = [c.id for c in configs if c.group == mcp_setup.MAIN]
    assert main == ["claude-code", "codex", "gemini", "opencode"]
    assert all(c.group == mcp_setup.OTHER for c in configs if c.id not in main)


def test_codex_config_is_toml():
    tomllib = pytest.importorskip("tomllib")
    configs = _by_id(mcp_setup.build_configs(URL, "tok", local=False))
    data = tomllib.loads(configs["codex"].code)
    assert data["mcp_servers"]["cloutfox"]["url"] == URL
    assert data["mcp_servers"]["cloutfox"]["http_headers"]["Authorization"] == "Bearer tok"


def test_opencode_uses_mcp_servers_and_disables_oauth():
    configs = _by_id(mcp_setup.build_configs(URL, "tok", local=False))
    data = json.loads(configs["opencode"].code)
    server = data["mcp"]["servers"]["cloutfox"]
    assert server["type"] == "remote"
    assert server["url"] == URL
    assert server["oauth"] is False
    assert server["headers"]["Authorization"] == "Bearer tok"
    assert data["$schema"] == "https://opencode.ai/config.json"


def test_client_shapes_match_their_docs():
    configs = _by_id(mcp_setup.build_configs(URL, "tok", local=False))
    gemini = json.loads(configs["gemini"].code)["mcpServers"]["cloutfox"]
    assert gemini["httpUrl"] == URL
    cline = json.loads(configs["cline"].code)["mcpServers"]["cloutfox"]
    assert cline["type"] == "streamableHttp"
    roo = json.loads(configs["roo"].code)["mcpServers"]["cloutfox"]
    assert roo["type"] == "streamable-http"
    kilo = json.loads(configs["kilo"].code)["mcp"]["cloutfox"]
    assert kilo["type"] == "remote" and kilo["oauth"] is False
    zed = json.loads(configs["zed"].code)["context_servers"]["cloutfox"]
    assert zed["url"] == URL
    amp = json.loads(configs["amp"].code)["amp.mcpServers"]["cloutfox"]
    assert amp["url"] == URL
    qwen = json.loads(configs["qwen"].code)["mcpServers"]["cloutfox"]
    assert qwen["httpUrl"] == URL
    lmstudio = json.loads(configs["lmstudio"].code)["mcpServers"]["cloutfox"]
    assert lmstudio["url"] == URL
    windsurf = json.loads(configs["windsurf"].code)["mcpServers"]["cloutfox"]
    assert windsurf["url"] == URL
    kiro = json.loads(configs["kiro"].code)["mcpServers"]["cloutfox"]
    assert kiro["url"] == URL


def test_local_desktop_config_uses_stdio_bridge():
    configs = _by_id(
        mcp_setup.build_configs(
            "http://127.0.0.1:8000/mcp",
            None,
            local=True,
            python="py",
            api_url="http://127.0.0.1:8000",
        ),
    )
    desktop = json.loads(configs["claude-desktop"].code)["mcpServers"]["cloutfox"]
    assert desktop["command"] == "py"
    assert desktop["args"] == [str(mcp_setup.MCP_SCRIPT)]
    assert desktop["env"] == {"CLOUTFOX_URL": "http://127.0.0.1:8000"}
    assert mcp_setup.MCP_SCRIPT.exists()


def test_connect_command_for_cli_clients():
    assert mcp_setup.connect_command("claude-code", URL, "tok")[:5] == [
        "claude",
        "mcp",
        "add",
        "--scope",
        "user",
    ]
    opencode = mcp_setup.connect_command("opencode", URL, "tok")
    assert opencode[:4] == ["opencode", "mcp", "add", "cloutfox"]
    assert opencode[-1] == "--global"
    assert "Authorization=Bearer tok" in opencode
    kilo = mcp_setup.connect_command("kilo", URL, "tok")
    assert kilo[:4] == ["kilo", "mcp", "add", "cloutfox"]
    assert "Authorization=Bearer tok" in kilo
    assert mcp_setup.connect_command("cursor", URL, "tok") is None


def _mcp_client(token):
    from starlette.applications import Starlette

    route, lifespan = mcp_http.build("http://127.0.0.1:1", token)

    async def _lifespan(_app):
        async with lifespan:
            yield

    from contextlib import asynccontextmanager

    return TestClient(Starlette(routes=[route], lifespan=asynccontextmanager(_lifespan)))


_INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "1"},
    },
}
_HEADERS = {"Accept": "application/json, text/event-stream"}


def test_mcp_endpoint_requires_token():
    with _mcp_client("x" * 32) as client:
        assert client.post("/mcp", json=_INIT, headers=_HEADERS).status_code == 401
        ok = client.post(
            "/mcp",
            json=_INIT,
            headers={**_HEADERS, "Authorization": "Bearer " + "x" * 32},
        )
        assert ok.status_code == 200
        assert ok.json()["result"]["serverInfo"]["name"] == "cloutfox"


def test_stdio_server_never_runs_under_pythonw(tmp_path):
    from src.services.mcp_setup import console_python

    gui = tmp_path / "pythonw.exe"
    assert console_python(str(gui)) == str(gui)
    (tmp_path / "python.exe").touch()
    assert console_python(str(gui)) == str(tmp_path / "python.exe")
    assert console_python("/usr/bin/python3") == "/usr/bin/python3"
