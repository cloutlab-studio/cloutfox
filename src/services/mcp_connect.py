"""Connect an MCP client by writing its config file or running its own command."""

from __future__ import annotations

import contextlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

from . import mcp_setup

MAX_CONFIG = 5 * 1024 * 1024
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None


def info(home: pathlib.Path | None = None, which=shutil.which) -> dict[str, dict]:
    paths = mcp_setup.config_paths(home)
    result: dict[str, dict] = {}
    for client_id, target in mcp_setup.CONNECT.items():
        if target.kind == "manual":
            result[client_id] = {"available": False, "kind": "manual", "target": ""}
            continue
        if target.kind == "command":
            result[client_id] = {
                "available": bool(which(target.executable)),
                "kind": "command",
                "target": target.executable,
            }
            continue
        path = paths[target.path_key]
        available = path.parent.is_dir()
        if not available and target.create_parent:
            available = vscode_installed(home)
        result[client_id] = {
            "available": available,
            "kind": "file",
            "target": mcp_setup.display_path(path, home),
        }
    return result


def connect(
    client_id: str,
    mcp_url: str,
    api_url: str,
    token: str | None,
    *,
    home: pathlib.Path | None = None,
    which=shutil.which,
    runner=subprocess.run,
) -> dict:
    target = mcp_setup.CONNECT.get(client_id)
    if target is None:
        return {"ok": False, "error": "unknown client"}
    if target.kind == "manual":
        return {"ok": False, "error": "this client is set up by hand"}
    configs = mcp_setup.build_configs(
        mcp_url,
        token,
        local=True,
        api_url=api_url,
        home=home,
    )
    config = next((item for item in configs if item.id == client_id), None)
    if config is None:
        return {"ok": False, "error": "unknown client"}
    if target.kind == "command":
        return _run_command(
            config,
            target,
            client_id,
            mcp_url,
            token,
            which=which,
            runner=runner,
        )
    return _write_file(config, target, token, home=home)


def vscode_installed(home: pathlib.Path | None = None) -> bool:
    home = pathlib.Path(home) if home is not None else pathlib.Path.home()
    if sys.platform == "win32":
        candidates = [mcp_setup._appdata(home) / "Code", home / ".vscode"]
    elif sys.platform == "darwin":
        candidates = [
            home / "Library" / "Application Support" / "Code",
            home / ".vscode",
        ]
    else:
        candidates = [
            home / ".config" / "Code",
            home / ".vscode",
            home / ".var" / "app" / "com.visualstudio.code" / "config" / "Code",
        ]
    return any(path.is_dir() for path in candidates)


def _run_command(config, target, client_id, mcp_url, token, *, which, runner) -> dict:
    executable = which(target.executable)
    if not executable:
        return {"ok": False, "error": f"{target.executable} was not found"}
    argv = mcp_setup.connect_command(client_id, mcp_url, token)
    if not argv:
        return {"ok": False, "error": "no command for this client"}
    argv[0] = executable
    try:
        done = runner(
            argv,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "the command timed out"}
    except OSError as exc:
        return {"ok": False, "error": _mask(str(exc), token)}
    output = "\n".join(
        part.strip() for part in (done.stdout or "", done.stderr or "") if part.strip()
    )
    output = _mask(output, token)[-800:]
    if done.returncode != 0:
        return {"ok": False, "error": output or f"exit code {done.returncode}"}
    return {"ok": True, "name": config.name, "detail": output}


def _write_file(config, target, token, *, home) -> dict:
    home_path = (pathlib.Path(home) if home is not None else pathlib.Path.home()).resolve()
    path = mcp_setup.config_paths(home)[target.path_key]
    if path.is_symlink():
        return {"ok": False, "error": "the config is a symlink"}
    resolved = path.resolve()
    if not resolved.is_relative_to(home_path):
        return {"ok": False, "error": "the config is outside your home folder"}
    if not path.parent.is_dir():
        if not target.create_parent or not vscode_installed(home_path):
            return {"ok": False, "error": f"{config.name} was not found on this computer"}
        try:
            path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
    if path.exists():
        if not path.is_file():
            return {"ok": False, "error": "the config path is not a file"}
        if path.stat().st_size > MAX_CONFIG:
            return {"ok": False, "error": "the config file is too large"}
    try:
        if target.format == "toml":
            return _write_toml(config, path, token)
        entry = _json_entry(config.code, target.key)
        return _write_json(path, target.key, entry, config.name)
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": _mask(str(exc), token)}


def _json_entry(code: str, key: tuple[str, ...]) -> dict:
    data = json.loads(code)
    for part in key:
        data = data[part]
    return data


def _write_json(path: pathlib.Path, key: tuple[str, ...], entry: dict, name: str) -> dict:
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    if text.strip():
        try:
            data = json.loads(text)
        except ValueError as exc:
            return {"ok": False, "error": f"the config is not valid JSON: {exc}"}
    else:
        data = {}
    if not isinstance(data, dict):
        return {"ok": False, "error": "the config is not a JSON object"}
    node = data
    for part in key[:-1]:
        child = node.get(part)
        if child is None:
            child = {}
            node[part] = child
        if not isinstance(child, dict):
            return {"ok": False, "error": f"{part} in the config is not an object"}
        node = child
    if node.get(key[-1]) == entry:
        return {"ok": True, "name": name, "action": "unchanged"}
    node[key[-1]] = entry
    new_text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    action = "updated" if path.exists() else "added"
    _backup(path)
    _write_atomic(path, new_text)
    return {"ok": True, "name": name, "action": action}


def _write_toml(config, path: pathlib.Path, token: str | None) -> dict:
    block = config.code.rstrip() + "\n"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    lines = text.splitlines()
    bounds = _codex_bounds(lines)
    if bounds is None:
        prefix = text.rstrip() + "\n\n" if text.strip() else ""
        new_text = prefix + block
    else:
        start, end = bounds
        updated = _codex_update(lines[start:end], config)
        new_text = "\n".join([*lines[:start], *updated, *lines[end:]]).rstrip() + "\n"
    if new_text == text:
        return {"ok": True, "name": config.name, "action": "unchanged"}
    if tomllib is not None:
        try:
            tomllib.loads(new_text)
        except ValueError as exc:
            return {"ok": False, "error": f"the config is not valid TOML: {exc}"}
    action = "updated" if path.exists() else "added"
    _backup(path)
    _write_atomic(path, new_text)
    return {"ok": True, "name": config.name, "action": action}


def _codex_bounds(lines: list[str]) -> tuple[int, int] | None:
    start = next(
        (i for i, line in enumerate(lines) if line.strip() == "[mcp_servers.cloutfox]"),
        None,
    )
    if start is None:
        return None
    end = len(lines)
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if (
            stripped.startswith("[")
            and stripped != "[mcp_servers.cloutfox]"
            and not stripped.startswith("[mcp_servers.cloutfox.")
        ):
            end = i
            break
    return start, end


def _codex_update(block: list[str], config) -> list[str]:
    if any(line.strip().startswith("[mcp_servers.cloutfox.") for line in block):
        raise ValueError("the existing Codex entry has a subtable; edit it by hand")
    code_lines = config.code.strip().splitlines()
    new_url = next(line for line in code_lines if _toml_key(line) == "url")
    new_headers = next(
        (line for line in code_lines if _toml_key(line) == "http_headers"),
        "",
    )
    result: list[str] = []
    seen_url = False
    seen_headers = False
    for line in block:
        key = _toml_key(line)
        if key == "url":
            if not seen_url:
                result.append(new_url)
                seen_url = True
            continue
        if key == "http_headers":
            if new_headers and not seen_headers:
                result.append(new_headers)
                seen_headers = True
            continue
        result.append(line)
    if not seen_url:
        result.insert(1, new_url)
    if new_headers and not seen_headers:
        at = next(
            (i for i, line in enumerate(result) if _toml_key(line) == "url"),
            0,
        )
        result.insert(at + 1, new_headers)
    return result


def _toml_key(line: str) -> str:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return ""
    return stripped.split("=", 1)[0].strip()


def _backup(path: pathlib.Path) -> None:
    if not path.exists():
        return
    backup = path.with_name(path.name + ".cloutfox.bak")
    if backup.is_symlink():
        raise OSError("the backup path is a symlink")
    shutil.copy2(path, backup)
    os.chmod(backup, 0o600)


def _write_atomic(path: pathlib.Path, text: str) -> None:
    mode = 0o600
    if path.exists():
        mode = path.stat().st_mode & 0o777
    tmp = path.with_name(path.name + ".cloutfox.tmp")
    try:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _mask(text: str, token: str | None) -> str:
    if token and text:
        return text.replace(token, "<token>")
    return text
