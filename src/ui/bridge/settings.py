"""Settings, about and support, agents (MCP) and updates."""

from __future__ import annotations

import contextlib
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import asdict
from typing import Any

from ...core.config import API_TOKEN
from ...core.settings import SEARCH_ENGINES
from ...core.strings import STRINGS, current_language, get_string, set_language
from ...services import mcp_connect as mcp_connect_service
from ...services import mcp_setup
from ...services.browser import (
    extensions,
    warmup,
)
from ...utils.validation import (
    validate_profile_name,
)
from .common import (
    _UI_SETTINGS,
    API_URL,
    HEAP_WARN,
    MCP_URL,
    MOTIONS,
    THEMES,
    _error,
    logger,
)


class SettingsMixin:
    # --- settings -------------------------------------------------------------------

    def settings(self) -> dict:
        s = asdict(self._c.settings.current)
        s["language"] = s["language"] or current_language()
        return s

    def settings_update(self, changes: dict) -> dict:
        clean: dict[str, Any] = {}
        for key, value in changes.items():
            kind = _UI_SETTINGS.get(key)
            if (
                kind is None
                or not isinstance(value, kind)
                or (kind is int and isinstance(value, bool))
            ):
                return _error(key)
            clean[key] = value
        if "warmup_sites" in clean:
            clean["warmup_sites"] = [
                s.strip()
                for s in clean["warmup_sites"]
                if isinstance(s, str) and warmup.normalize(s.strip())
            ]
        if "motion" in clean and clean["motion"] not in MOTIONS:
            return _error("motion")
        if "theme" in clean and clean["theme"] not in THEMES:
            return _error("theme")
        if "search_engine" in clean and clean["search_engine"] not in SEARCH_ENGINES:
            return _error("search_engine")
        if "sound_volume" in clean:
            clean["sound_volume"] = max(0, min(100, clean["sound_volume"]))
        if "language" in clean:
            if clean["language"] not in STRINGS:
                return _error("language")
            set_language(clean["language"])
        before = self._c.settings.current.geo_guard
        self._c.settings.update(**clean)
        if "geo_guard" in clean and clean["geo_guard"] != before:
            self._log(get_string("geo_guard_on" if clean["geo_guard"] else "geo_guard_off"))
        if "warmup_sites" in clean:
            self._log(get_string("warmup_sites_saved", count=len(clean["warmup_sites"])))
        if clean.get("auto_update_check") is True:
            self._update_tick(force=True)
        return self.settings()

    def extension_add(self, folder: bool) -> dict:
        if folder:
            source = self._pick_folder()
        else:
            picked = self._pick_open(("Extensions (*.xpi *.zip *.crx)",))
            source = picked[0] if picked else None
        if not source:
            return {"cancelled": True}
        try:
            ext_id = extensions.install(source)
        except extensions.ExtensionError as e:
            message = get_string("extension_failed", error=e)
            self._log(message)
            return _error(message)
        message = get_string("extension_added", name=ext_id)
        self._log(message)
        return {"message": message}

    def extension_remove(self, ext_id: str) -> dict:
        extensions.remove(ext_id)
        message = get_string("extension_removed", name=ext_id)
        self._log(message)
        return {"message": message}

    def backup_dir(self) -> dict:
        folder = self._pick_folder()
        if not folder:
            return {"cancelled": True}
        self._c.settings.update(backup_dir=folder)
        return self.settings()

    def backup_now(self) -> dict:
        self._log(get_string("backup_running"))
        try:
            path = self._c.backups.run_now()
        except Exception as e:
            message = get_string("backup_failed", error=e)
            self._log(message)
            return _error(message)
        message = get_string("backup_done", path=path)
        self._log(message)
        return {"message": message}

    # --- about and support -----------------------------------------------------------

    def panel_ready(self, panel: dict | None = None) -> dict:
        """The page says it is alive and how heavy it is: logged, kept for diagnostics."""
        from ...services.diagnostics import clean_panel

        stats = clean_panel(panel)
        first = not self._panel_stats
        self._panel_stats = stats
        self._panel_beat = time.monotonic()
        if first:
            logger.info("Panel ready: %s", stats or "(no numbers)")
        else:
            heap = stats.get("heap_used")
            if isinstance(heap, (int, float)) and heap > HEAP_WARN:
                logger.warning(
                    "Panel memory grew to %d MB with %s nodes",
                    int(heap // (1024 * 1024)),
                    stats.get("dom_nodes"),
                )
            else:
                logger.debug("Panel stats: %s", stats)
        return {}

    def _panel_alive(self, within: float = 120.0) -> bool:
        return bool(self._panel_beat) and time.monotonic() - self._panel_beat < within

    def _panel_last(self) -> dict:
        return dict(self._panel_stats)

    def diagnostics_export(self, panel: dict | None = None) -> dict:
        """Save a ZIP for a bug report: version, logs, processes, settings, no secrets."""
        path = self._pick_save("cloutfox-diagnostics.zip", ("ZIP (*.zip)",))
        if not path:
            return {"cancelled": True}
        from ...services import diagnostics

        try:
            diagnostics.export(self._c, pathlib.Path(path), panel)
        except OSError as e:
            message = get_string("diagnostics_failed", error=e)
            self._log(message)
            return _error(message)
        message = get_string("diagnostics_saved", path=path)
        self._log(message)
        return {"message": message}

    def open_data_folder(self) -> dict:
        """Reveal the folder with profiles, logs and settings in the file manager."""
        from ...core.config import PROFILES_FILE

        return self._open_folder(pathlib.Path(PROFILES_FILE).resolve().parent)

    def open_downloads(self, name: str) -> dict:
        """Reveal the folder where this profile's browser keeps its downloads."""
        from ...services.browser.control import download_dir_for

        valid, message = validate_profile_name(name)
        if not valid:
            return _error(message)
        return self._open_folder(pathlib.Path(download_dir_for(name)))

    def _open_folder(self, folder: pathlib.Path) -> dict:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(folder))  # noqa: S606 - opening a folder, not a program
            else:
                opener = "open" if sys.platform == "darwin" else "xdg-open"
                subprocess.Popen([opener, str(folder)])
        except OSError as e:
            message = get_string("open_folder_failed", error=e)
            self._log(message)
            return _error(message)
        return {}

    # --- agents (MCP) ---------------------------------------------------------------

    def mcp_info(self, real_token: bool) -> dict:
        token = None
        if API_TOKEN:
            token = API_TOKEN if real_token else mcp_setup.TOKEN_PLACEHOLDER
        configs = mcp_setup.build_configs(MCP_URL, token, local=True, api_url=API_URL)
        dicts = mcp_setup.as_dicts(configs)
        connect = mcp_connect_service.info()
        for config in dicts:
            config["connect"] = connect.get(
                config["id"],
                {"available": False, "kind": "manual", "target": ""},
            )
            if config["where"] == mcp_setup.WHERE_TERMINAL:
                config["where"] = get_string("mcp_where_terminal")
        return {"url": MCP_URL, "has_token": bool(API_TOKEN), "configs": dicts}

    def mcp_connect(self, client_id: str) -> dict:
        result = mcp_connect_service.connect(
            str(client_id),
            MCP_URL,
            API_URL,
            API_TOKEN or None,
        )
        name = result.get("name") or str(client_id)
        if result.get("ok"):
            self._log(get_string("mcp_connected_log", name=name))
        else:
            error = str(result.get("error", "")).replace("{", "(").replace("}", ")")
            self._log(get_string("mcp_connect_failed_log", name=name, error=error))
        return result

    def mcp_health(self) -> dict:
        try:
            with urllib.request.urlopen(f"{API_URL}/api/v1/health", timeout=3):
                return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}

    def update_check(self) -> dict:
        """Ask GitHub for the newest release: opt-in, one request, nothing about this machine."""
        return self._check_updates(quiet=False)

    def update_dismiss(self, version: str | None = None) -> dict:
        """Hide the banner for this version (the next one shows again)."""
        latest = version or (self._update or {}).get("latest", "")
        self._c.settings.update(update_skipped=latest)
        if self._update is not None:
            self._update = {**self._update, "skipped": True}
        self._changed()
        return {}

    def update_state(self) -> dict:
        """What the update installer is doing right now, for the progress dialog."""
        with self._update_state_lock:
            return dict(self._update_state)

    def _set_update_state(self, **values: Any) -> None:
        with self._update_state_lock:
            self._update_state.update(values)

    def update_install(self) -> dict:
        """Download this platform's release file, put it in place and restart CloutFox.

        Running browsers are stopped by the normal close (they save their tabs);
        the panel asks first. Nothing changes when the download, the checksum or
        the password prompt fails: the app stays open on the old version.
        """
        from ...api.app import VERSION
        from ...services import updates

        if not self._install_lock.acquire(blocking=False):
            message = get_string("update_busy")
            self._set_update_state(stage="error", error=message)
            return _error(message)
        try:
            self._set_update_state(
                stage="checking",
                version="",
                percent=0,
                done=0,
                total=0,
                message="",
                error="",
            )
            info = self._update or self._check_updates(quiet=False)
            if info.get("error"):
                message = str(info["error"])
                self._set_update_state(stage="error", error=message)
                return _error(message)
            if not info.get("available"):
                message = get_string("update_none", version=VERSION)
                self._set_update_state(stage="error", error=message)
                return _error(message)
            version = info["latest"]
            self._set_update_state(stage="checking", version=version)
            target = updates.plan(version)
            if target is None:
                message = get_string("update_no_install", url=info["url"])
                self._set_update_state(stage="error", version=version, error=message)
                self._log(message)
                return _error(message)
            self._log(get_string("update_downloading", version=version))
            release = self._release or updates.Release(version, info["url"])

            def progress(done: int, total: int) -> None:
                percent = min(100, int(done * 100 / total)) if total else 0
                stage = "verifying" if total and done >= total else "downloading"
                self._set_update_state(
                    stage=stage,
                    version=version,
                    percent=percent,
                    done=done,
                    total=total,
                )

            try:
                file = updates.download(
                    target,
                    release,
                    say=self._log,
                    progress=progress,
                )
                self._set_update_state(
                    stage="installing",
                    version=version,
                    percent=100,
                    message=get_string("update_installing"),
                )
                if target.kind in ("deb", "rpm"):
                    self._log(get_string("update_password"))
                    # Files are replaced under the running app: stop the browsers first.
                    self._c.browser_launcher.shutdown_all()
                updates.install(target, file, os.getpid(), say=self._log)
            except updates.UpdateError as e:
                message = get_string("update_install_failed", error=e)
                self._set_update_state(stage="error", version=version, error=message)
                self._log(message)
                return _error(message)
            except Exception as e:
                message = get_string("update_install_failed", error=e)
                self._set_update_state(stage="error", version=version, error=message)
                self._log(message)
                return _error(message)
            message = get_string("update_installing")
            self._set_update_state(
                stage="restarting",
                version=version,
                percent=100,
                message=message,
            )
            self._log(message)
            self._quit_soon()
            return {"message": message, "kind": target.kind}
        finally:
            self._install_lock.release()

    def restart_app(self) -> dict:
        """Close and start again: a system update replaced CloutFox under the running app."""
        from ...services import updates

        target = updates.plan(updates.installed_version() or "0")
        if sys.platform == "win32":
            exe = pathlib.Path(sys.executable).parent.parent / "CloutFox.exe"
            command = [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-Command",
                f"Wait-Process -Id {os.getpid()} -Timeout 300 -ErrorAction SilentlyContinue; "
                f"Start-Process -FilePath '{str(exe).replace(chr(39), chr(39) * 2)}'",
            ]
        else:
            command = updates.relaunch_command(target, os.getpid())
        try:
            updates.spawn_detached(command)
        except OSError as e:
            return _error(str(e))
        self._quit_soon()
        return {"message": get_string("update_restarting")}

    def _quit_soon(self, delay: float = 1.5) -> None:
        """Close the window shortly, so the page can still show the answer."""

        def close() -> None:
            time.sleep(delay)
            if self._window is not None:
                with contextlib.suppress(Exception):
                    self._window.destroy()

        threading.Thread(target=close, daemon=True, name="update-quit").start()

    def _installed_newer(self) -> str | None:
        """A version on disk newer than the one running (apt or dnf updated it), cached by mtime."""
        from ...api.app import VERSION
        from ...services import updates

        path = updates.APP / "src" / "api" / "app.py"
        try:
            stamp = path.stat().st_mtime
        except OSError:
            return None
        if self._disk_stamp != stamp:
            self._disk_stamp = stamp
            self._disk_version = updates.installed_version()
        found = self._disk_version
        return found if found and updates.is_newer(found, VERSION) else None

    def _check_updates(self, quiet: bool) -> dict:
        """One request to GitHub; with `quiet` a failure stays in the log."""
        from ...api.app import VERSION
        from ...services import updates

        with self._update_lock:
            try:
                release = updates.latest()
            except updates.UpdateError as e:
                if not quiet:
                    message = get_string("update_check_failed", error=e)
                    self._log(message)
                else:
                    logger.debug("Update check failed: %s", e)
                return _error(str(e)) if not quiet else {}
            self._release = release
            newer = updates.is_newer(release.version, VERSION)
            skipped = self._c.settings.current.update_skipped == release.version
            self._update = {
                "available": newer,
                "current": VERSION,
                "latest": release.version,
                "url": release.url,
                "skipped": skipped,
            }
            self._c.settings.update(last_update_check=time.strftime("%Y-%m-%dT%H:%M:%S"))
        if newer:
            message = get_string("update_available", version=release.version)
            self._log(message)
            self._changed()
        elif quiet:
            return {}
        else:
            message = get_string("update_none", version=VERSION)
        return {**self._update, "message": message}

    def _update_tick(self, force: bool = False) -> None:
        """The update check, in the background, when the person allowed it.

        A start or a switch turned on asks right away; the hourly watch uses `due`
        so a long-running app still asks only once a day.
        """
        from ...services.updates import due

        settings = self._c.settings.current
        if not settings.auto_update_check:
            return
        if not force and not due(settings.last_update_check):
            return

        with self._update_tick_lock:
            if self._update_checking:
                return
            self._update_checking = True

        def run() -> None:
            try:
                self._check_updates(quiet=True)
            except Exception as e:  # never break the app for an update check
                logger.debug("Update check crashed: %s", e)
            finally:
                with self._update_tick_lock:
                    self._update_checking = False

        threading.Thread(target=run, daemon=True, name="update-check").start()

    def _start_update_watch(self) -> None:
        """Check again while the app stays open, not only at startup."""
        if self._update_watch_started:
            return
        self._update_watch_started = True

        def loop() -> None:
            while True:
                time.sleep(3600)
                self._update_tick()

        threading.Thread(target=loop, daemon=True, name="update-watch").start()
