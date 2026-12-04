"""Ready-to-paste MCP client configurations, shared by the desktop app and the REST API."""

from __future__ import annotations

import json
import os
import pathlib
import sys
from dataclasses import asdict, dataclass

TOKEN_PLACEHOLDER = "<CLOUTFOX_API_TOKEN>"
WHERE_TERMINAL = "Terminal"
MCP_SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "cloutfox_mcp.py"

MAIN = "main"
OTHER = "other"


@dataclass
class ClientConfig:
    id: str
    name: str
    group: str
    where: str
    language: str
    code: str
    note: str = ""


@dataclass(frozen=True)
class ConnectTarget:
    kind: str
    path_key: str = ""
    key: tuple[str, ...] = ()
    format: str = ""
    executable: str = ""
    create_parent: bool = False


CONNECT: dict[str, ConnectTarget] = {
    "claude-code": ConnectTarget(kind="command", executable="claude"),
    "codex": ConnectTarget(
        kind="file",
        path_key="codex",
        key=("mcp_servers", "cloutfox"),
        format="toml",
    ),
    "gemini": ConnectTarget(
        kind="file",
        path_key="gemini",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "opencode": ConnectTarget(kind="command", executable="opencode"),
    "cursor": ConnectTarget(
        kind="file",
        path_key="cursor",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "vscode": ConnectTarget(
        kind="file",
        path_key="copilot",
        key=("mcpServers", "cloutfox"),
        format="json",
        create_parent=True,
    ),
    "claude-desktop": ConnectTarget(
        kind="file",
        path_key="claude-desktop",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "cline": ConnectTarget(
        kind="file",
        path_key="cline",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "roo": ConnectTarget(kind="manual"),
    "kilo": ConnectTarget(kind="command", executable="kilo"),
    "kiro": ConnectTarget(
        kind="file",
        path_key="kiro",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "zed": ConnectTarget(kind="manual"),
    "windsurf": ConnectTarget(
        kind="file",
        path_key="devin",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "qwen": ConnectTarget(
        kind="file",
        path_key="qwen",
        key=("mcpServers", "cloutfox"),
        format="json",
    ),
    "amp": ConnectTarget(
        kind="file",
        path_key="amp",
        key=("amp.mcpServers", "cloutfox"),
        format="json",
    ),
    "lmstudio": ConnectTarget(kind="manual"),
}


def console_python(executable: str = sys.executable) -> str:
    """The interpreter for a stdio server: the app may run under pythonw.exe,
    which has no console streams, so its python.exe sibling is used instead."""
    path = pathlib.Path(executable)
    if path.name.lower() == "pythonw.exe":
        console = path.with_name("python.exe")
        if console.exists():
            return str(console)
    return executable


def _appdata(home: pathlib.Path) -> pathlib.Path:
    value = os.environ.get("APPDATA")
    return pathlib.Path(value) if value else home / "AppData" / "Roaming"


def config_paths(home: pathlib.Path | None = None) -> dict[str, pathlib.Path]:
    """Where each desktop client keeps its MCP configuration on this platform."""
    home = pathlib.Path(home) if home is not None else pathlib.Path.home()
    if sys.platform == "win32":
        appdata = _appdata(home)
        claude = appdata / "Claude" / "claude_desktop_config.json"
        devin = appdata / "devin" / "mcp_config.json"
        amp = appdata / "amp" / "settings.json"
        zed = appdata / "Zed" / "settings.json"
    else:
        claude = home / ".config" / "Claude" / "claude_desktop_config.json"
        if sys.platform == "darwin":
            claude = (
                home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
            )
        devin = home / ".config" / "devin" / "mcp_config.json"
        amp = home / ".config" / "amp" / "settings.json"
        zed = home / ".config" / "zed" / "settings.json"
    return {
        "codex": home / ".codex" / "config.toml",
        "cursor": home / ".cursor" / "mcp.json",
        "copilot": home / ".copilot" / "mcp-config.json",
        "gemini": home / ".gemini" / "settings.json",
        "qwen": home / ".qwen" / "settings.json",
        "cline": home / ".cline" / "data" / "settings" / "cline_mcp_settings.json",
        "kiro": home / ".kiro" / "settings" / "mcp.json",
        "devin": devin,
        "amp": amp,
        "claude-desktop": claude,
        "opencode": home / ".config" / "opencode" / "opencode.json",
        "kilo": home / ".config" / "kilo" / "kilo.jsonc",
        "zed": zed,
    }


def display_path(path: pathlib.Path, home: pathlib.Path | None = None) -> str:
    """A short path for the page: ~/..., %USERPROFILE%\\..., or %APPDATA%\\... ."""
    home = pathlib.Path(home) if home is not None else pathlib.Path.home()
    if sys.platform == "win32":
        appdata = _appdata(home)
        for prefix, base in (("%APPDATA%", appdata), ("%USERPROFILE%", home)):
            try:
                rest = path.relative_to(base)
            except ValueError:
                continue
            return prefix + "\\" + "\\".join(rest.parts)
        return str(path)
    try:
        rest = path.relative_to(home)
    except ValueError:
        return str(path)
    return "~/" + "/".join(rest.parts)


def _json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def _toml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _entry(url: str, token: str | None, *, key: str = "url") -> dict:
    entry: dict = {key: url}
    if token:
        entry["headers"] = {"Authorization": f"Bearer {token}"}
    return entry


def _codex(url: str, token: str | None) -> str:
    lines = ["[mcp_servers.cloutfox]", f"url = {_toml(url)}"]
    if token:
        lines.append(f"http_headers = {{ Authorization = {_toml(f'Bearer {token}')} }}")
    return "\n".join(lines) + "\n"


def build_configs(
    mcp_url: str,
    token: str | None,
    *,
    local: bool,
    python: str | None = None,
    api_url: str | None = None,
    home: pathlib.Path | None = None,
) -> list[ClientConfig]:
    """Configs for common MCP clients.

    `token` is the real token, a placeholder, or None when the API has none.
    `local` adds a Claude Desktop config that starts CloutFox's stdio MCP
    server on this machine; otherwise Claude Desktop goes through mcp-remote.
    """
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    header_flag = f' --header "Authorization: Bearer {token}"' if token else ""
    paths = config_paths(home)
    configs: list[ClientConfig] = [
        ClientConfig(
            id="claude-code",
            name="Claude Code",
            group=MAIN,
            where=WHERE_TERMINAL,
            language="bash",
            code=f"claude mcp add --scope user --transport http cloutfox {mcp_url}{header_flag}",
        ),
        ClientConfig(
            id="codex",
            name="Codex",
            group=MAIN,
            where=display_path(paths["codex"], home),
            language="toml",
            code=_codex(mcp_url, token),
            note="mcp_note_codex",
        ),
        ClientConfig(
            id="gemini",
            name="Gemini CLI",
            group=MAIN,
            where=display_path(paths["gemini"], home),
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token, key="httpUrl")}}),
        ),
        ClientConfig(
            id="opencode",
            name="OpenCode",
            group=MAIN,
            where=display_path(paths["opencode"], home),
            language="json",
            code=_json(
                {
                    "$schema": "https://opencode.ai/config.json",
                    "mcp": {
                        "servers": {
                            "cloutfox": {
                                "type": "remote",
                                "url": mcp_url,
                                "oauth": False,
                                **({"headers": headers} if headers else {}),
                            }
                        }
                    },
                }
            ),
            note="mcp_note_opencode",
        ),
        ClientConfig(
            id="cursor",
            name="Cursor",
            group=OTHER,
            where=display_path(paths["cursor"], home),
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token)}}),
        ),
        ClientConfig(
            id="vscode",
            name="VS Code / Copilot",
            group=OTHER,
            where=display_path(paths["copilot"], home),
            language="json",
            code=_json(
                {
                    "mcpServers": {
                        "cloutfox": {
                            "type": "http",
                            "url": mcp_url,
                            **({"headers": headers} if headers else {}),
                            "tools": ["*"],
                        }
                    }
                }
            ),
            note="mcp_note_vscode",
        ),
        ClientConfig(
            id="claude-desktop",
            name="Claude Desktop",
            group=OTHER,
            where=display_path(paths["claude-desktop"], home),
            language="json",
            code=_desktop_code(token, local=local, python=python, api_url=api_url, url=mcp_url),
            note="mcp_note_desktop",
        ),
        ClientConfig(
            id="cline",
            name="Cline",
            group=OTHER,
            where=display_path(paths["cline"], home),
            language="json",
            code=_json(
                {
                    "mcpServers": {
                        "cloutfox": {
                            "type": "streamableHttp",
                            "url": mcp_url,
                            **({"headers": headers} if headers else {}),
                            "disabled": False,
                            "autoApprove": [],
                        }
                    }
                }
            ),
            note="mcp_note_cline",
        ),
        ClientConfig(
            id="roo",
            name="Roo Code",
            group=OTHER,
            where=".roo/mcp.json",
            language="json",
            code=_json(
                {
                    "mcpServers": {
                        "cloutfox": {
                            "type": "streamable-http",
                            "url": mcp_url,
                            **({"headers": headers} if headers else {}),
                        }
                    }
                }
            ),
            note="mcp_note_roo",
        ),
        ClientConfig(
            id="kilo",
            name="Kilo Code",
            group=OTHER,
            where=display_path(paths["kilo"], home),
            language="jsonc",
            code=_json(
                {
                    "mcp": {
                        "cloutfox": {
                            "type": "remote",
                            "url": mcp_url,
                            **({"headers": headers} if headers else {}),
                            "oauth": False,
                            "enabled": True,
                        }
                    }
                }
            ),
            note="mcp_note_kilo",
        ),
        ClientConfig(
            id="kiro",
            name="Kiro",
            group=OTHER,
            where=display_path(paths["kiro"], home),
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token)}}),
        ),
        ClientConfig(
            id="zed",
            name="Zed",
            group=OTHER,
            where=display_path(paths["zed"], home),
            language="json",
            code=_json({"context_servers": {"cloutfox": _entry(mcp_url, token)}}),
            note="mcp_note_zed",
        ),
        ClientConfig(
            id="windsurf",
            name="Windsurf / Devin",
            group=OTHER,
            where=display_path(paths["devin"], home),
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token)}}),
            note="mcp_note_windsurf",
        ),
        ClientConfig(
            id="qwen",
            name="Qwen Code",
            group=OTHER,
            where=display_path(paths["qwen"], home),
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token, key="httpUrl")}}),
        ),
        ClientConfig(
            id="amp",
            name="Amp",
            group=OTHER,
            where=display_path(paths["amp"], home),
            language="json",
            code=_json({"amp.mcpServers": {"cloutfox": _entry(mcp_url, token)}}),
        ),
        ClientConfig(
            id="lmstudio",
            name="LM Studio",
            group=OTHER,
            where="mcp.json",
            language="json",
            code=_json({"mcpServers": {"cloutfox": _entry(mcp_url, token)}}),
            note="mcp_note_lmstudio",
        ),
    ]
    return configs


def connect_command(
    client_id: str,
    mcp_url: str,
    token: str | None,
) -> list[str] | None:
    """The client's own `mcp add` command for clients that keep JSONC configs."""
    if client_id == "claude-code":
        argv = [
            "claude",
            "mcp",
            "add",
            "--scope",
            "user",
            "--transport",
            "http",
            "cloutfox",
            mcp_url,
        ]
        if token:
            argv += ["--header", f"Authorization: Bearer {token}"]
        return argv
    if client_id == "opencode":
        argv = ["opencode", "mcp", "add", "cloutfox", "--url", mcp_url]
        if token:
            argv += ["--header", f"Authorization=Bearer {token}"]
        return [*argv, "--global"]
    if client_id == "kilo":
        argv = ["kilo", "mcp", "add", "cloutfox", "--url", mcp_url]
        if token:
            argv += ["--header", f"Authorization=Bearer {token}"]
        return argv
    return None


def _desktop_code(
    token: str | None,
    *,
    local: bool,
    python: str | None,
    api_url: str | None,
    url: str,
) -> str:
    if local:
        env = {"CLOUTFOX_URL": api_url or url.rsplit("/mcp", 1)[0]}
        if token:
            env["CLOUTFOX_API_TOKEN"] = token
        server = {
            "command": python or console_python(),
            "args": [str(MCP_SCRIPT)],
            "env": env,
        }
    else:
        args = ["-y", "mcp-remote", url]
        server = {"command": "npx", "args": args}
        if token:
            args += ["--header", "Authorization:${CLOUTFOX_AUTH}"]
            server["env"] = {"CLOUTFOX_AUTH": f"Bearer {token}"}
    return _json({"mcpServers": {"cloutfox": server}})


def as_dicts(configs: list[ClientConfig]) -> list[dict]:
    return [asdict(c) for c in configs]
