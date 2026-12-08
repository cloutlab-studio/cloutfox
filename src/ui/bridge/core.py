"""The Bridge object: its state, wiring to the window, session and reading."""

from __future__ import annotations

import contextlib
import pathlib
import sys
import threading
import webbrowser
from collections.abc import Callable
from typing import Any

from ...core.container import Container
from ...core.strings import LANGUAGES, STRINGS, current_language, get_string, set_language
from ...models.profile import STATUSES, Profile
from ...services.browser import (
    camoufox_fetch,
    engine_progress,
    extensions,
    fingerprint,
)
from ...services.profile import bulk, importer
from ...utils.proxy_parser import mask_proxy
from ...utils.validation import (
    validate_http_url,
    validate_locale,
    validate_profile_name,
    validate_proxy_format,
    validate_timezone,
    validate_urls,
)
from .. import appearance
from ..runtime import Runtime
from .browsers import BrowsersMixin
from .common import (
    BACKUP_HOURS,
    BACKUP_KEEP,
    WARMUP_COUNTS,
    _error,
    logger,
    strings_table,
)
from .profiles import ProfilesMixin
from .security import SecurityMixin
from .settings import SettingsMixin


def _start_folder() -> str:
    """Where file dialogs open: Downloads when there is one, else the home folder."""
    home = pathlib.Path.home()
    downloads = home / "Downloads"
    if sys.platform.startswith("linux"):
        # Localized desktops name it differently ("Загрузки"); xdg-user-dirs knows.
        with contextlib.suppress(OSError, ValueError):
            text = (home / ".config" / "user-dirs.dirs").read_text(encoding="utf-8")
            for line in text.splitlines():
                key, _, value = line.partition("=")
                if key.strip() == "XDG_DOWNLOAD_DIR":
                    downloads = pathlib.Path(value.strip().strip('"').replace("$HOME", str(home)))
    return str(downloads if downloads.is_dir() else home)


class Bridge(ProfilesMixin, BrowsersMixin, SecurityMixin, SettingsMixin):
    def __init__(self, container: Container, on_unlocked: Callable[[], None]) -> None:
        self._c = container
        self._on_unlocked = on_unlocked
        self._opened = False
        self._open_lock = threading.Lock()
        self._rt = Runtime(on_change=self._changed)
        self._window: Any = None
        self._pump: Any = None
        # fingerprint.json path -> (mtime, label)
        self._devices: dict[str, tuple[float, str]] = {}
        # What the page last said about itself (panel_ready) and when.
        self._panel_stats: dict = {}
        self._panel_beat = 0.0
        # Renderer crashes in this run, counted by the window; the page shows it.
        self._panel_restarts = 0
        # The last answer from GitHub about a newer version, if any.
        self._update: dict | None = None
        self._update_lock = threading.Lock()
        self._install_lock = threading.Lock()
        self._update_tick_lock = threading.Lock()
        self._update_checking = False
        self._update_watch_started = False
        self._update_state_lock = threading.Lock()
        self._update_state: dict[str, Any] = {
            "stage": "idle",
            "version": "",
            "percent": 0,
            "done": 0,
            "total": 0,
            "message": "",
            "error": "",
        }
        self._release: Any = None
        self._disk_stamp: float | None = None
        self._disk_version: str | None = None
        # The file chosen in "Many profiles" -> "From a file" and what it would create.
        self._import: tuple[str, importer.Plan] | None = None
        if language := container.settings.current.language:
            set_language(language)

    # --- wiring (not exposed: private names) -------------------------------------

    def _attach(self, window: Any, pump: Any) -> None:
        self._window = window
        self._pump = pump

    def _changed(self) -> None:
        if self._pump is not None:
            self._pump.changed()

    def _log(self, message: str) -> None:
        logger.info(message)
        line = self._rt.add_log(message)
        if self._pump is not None:
            self._pump.log(line)

    def _open(self) -> None:
        """Profiles are readable: build the services and start the API (once)."""
        with self._open_lock:
            if self._opened:
                return
            c = self._c
            c.profile_manager  # noqa: B018 - builds it; raises while locked
            bl = c.browser_launcher
            self._rt.track(set(c.profile_manager.profiles), bl.running_profile_names())
            self._opened = True
        self._on_unlocked()
        if self._pump is not None:
            self._pump.start()
        camoufox_fetch.start(self._log)
        self._update_tick(force=True)
        self._start_update_watch()

    def _dialog(self, kind: int, **kwargs: Any) -> list[str]:
        if self._window is None:
            return []
        # Without a folder Qt opens the working directory, which is the read-only
        # install folder in the packages: saving there fails with "access denied".
        kwargs.setdefault("directory", _start_folder())
        try:
            picked = self._window.create_file_dialog(kind, **kwargs)
        except Exception as e:
            logger.warning("File dialog failed: %s", e)
            return []
        if not picked:
            return []
        return [picked] if isinstance(picked, str) else list(picked)

    def _pick_open(self, types: tuple[str, ...], multiple: bool = False) -> list[str]:
        import webview

        return self._dialog(webview.FileDialog.OPEN, allow_multiple=multiple, file_types=types)

    def _pick_folder(self) -> str | None:
        import webview

        picked = self._dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    def _pick_save(self, filename: str, types: tuple[str, ...]) -> str | None:
        import webview

        picked = self._dialog(webview.FileDialog.SAVE, save_filename=filename, file_types=types)
        return picked[0] if picked else None

    def _device(self, name: str) -> str:
        path = self._c.profile_data.path(name)
        if path is None:
            return ""
        fp = pathlib.Path(fingerprint.fingerprint_path(str(path)))
        try:
            mtime = fp.stat().st_mtime
        except OSError:
            mtime = -1.0
        cached = self._devices.get(str(fp))
        if cached and cached[0] == mtime:
            return cached[1]
        info = fingerprint.summary(str(path))
        label = ""
        if info:
            cpu = f"{info['hardware_concurrency']} CPU"
            label = f"{info['screen']} · {cpu}" if info.get("screen") else cpu
        self._devices[str(fp)] = (mtime, label)
        return label

    def _row(self, p: Profile, running: set[str]) -> dict:
        c = self._c
        data = c.profile_data
        last = p.last_launch or {}
        scheme, _, host = mask_proxy(p.proxy).partition("://")
        warm = c.warmup.running(p.name)
        encrypted = data.is_encrypted(p.name)
        return {
            "name": p.name,
            "os": p.os_type,
            "engine": p.engine,
            "proxy": host,
            "scheme": scheme,
            "wireguard": p.wireguard,
            "timezone": p.timezone,
            "locale": p.locale,
            "tags": p.tags,
            "notes": p.notes,
            "status": p.status,
            "folder": p.folder,
            "temporary": p.temporary,
            "rotate": bool(p.proxy_rotate_url),
            "last": {"at": last.get("at"), "ip": last.get("ip"), "country": last.get("country")},
            "running": p.name in running,
            "loading": self._rt.is_loading(p.name),
            "failed": p.name in self._rt.failed,
            "since": self._rt.since(p.name),
            "warmup": {"done": warm["done"], "total": warm["total"]} if warm else None,
            "device": self._device(p.name),
            "encrypted": encrypted,
            # Encrypted and not open: its files cannot be read right now.
            "sealed": data.path(p.name) is None,
            "locked": data.needs_password(p.name),
        }

    def _validate_profile(self, form: dict) -> dict | None:
        checks = (
            ("name", validate_profile_name, form.get("name", "")),
            ("proxy", validate_proxy_format, form.get("proxy", "")),
            ("geo", validate_timezone, form.get("timezone", "")),
            ("geo", validate_locale, form.get("locale", "")),
            ("extra", validate_urls, form.get("start_urls", "")),
            ("extra", validate_http_url, form.get("proxy_rotate_url", "")),
        )
        for field, validate, value in checks:
            ok, message = validate(value)
            if not ok:
                return {"field": field, "error": message}
        return None

    # --- session ------------------------------------------------------------------

    def boot(self) -> dict:
        from ...api.app import VERSION

        return {
            "locked": self._c.security.locked,
            "language": current_language(),
            "languages": [{"value": code, "label": name} for code, name in LANGUAGES.items()],
            "strings": strings_table(),
            "settings": self.settings(),
            "system_theme": appearance.system_theme(),
            "version": VERSION,
            "platform": sys.platform,
            "panel_restarts": self._panel_restarts,
        }

    def unlock(self, password: str) -> dict:
        if self._c.security.unlock(password) == "wrong":
            return _error(get_string("password_wrong"))
        # A self-destruct password wiped everything and opens an empty app: the
        # page cannot tell the two apart, which is the point.
        self._open()
        return {}

    def unlock_recovery(self, key: str) -> dict:
        if not self._c.security.unlock_with_recovery(key.strip()):
            return _error(get_string("recovery_wrong"))
        self._open()
        return {}

    def start(self) -> dict:
        """Called by the page when no master password is set."""
        if self._c.security.locked:
            return _error(get_string("password_wrong"))
        self._open()
        return {}

    def set_language(self, code: str) -> dict:
        if code not in STRINGS:
            return _error(code)
        set_language(code)
        self._c.settings.update(language=code)
        return {"language": code, "strings": strings_table()}

    # --- reading ------------------------------------------------------------------

    def snapshot(self) -> dict:
        c = self._c
        pm, bl = c.profile_manager, c.browser_launcher
        running = bl.running_profile_names()
        self._rt.track(set(pm.profiles), running)
        return {
            "profiles": [self._row(p, running) for p in pm.list_profiles()],
            "help": [r.public() for r in c.human_requests.pending()],
            "master": c.vault.enabled,
            "update": self._update,
            "installed": self._installed_newer(),
            "downloads": engine_progress.snapshot(),
        }

    def log_history(self) -> list[dict]:
        return self._rt.log_lines()

    def profile_detail(self, name: str) -> dict | None:
        p = self._c.profile_manager.profiles.get(name)
        if p is None:
            return None
        return {
            "name": p.name,
            "proxy": p.proxy or "",
            "os": p.os_type,
            "engine": p.engine,
            "timezone": p.timezone or "",
            "locale": p.locale or "",
            "tags": ", ".join(p.tags),
            "notes": p.notes,
            "status": p.status,
            "folder": p.folder,
            "start_urls": "\n".join(p.start_urls),
            "proxy_rotate_url": p.proxy_rotate_url or "",
            "extensions": p.extensions,
            "wireguard": p.wireguard,
            "running": self._c.browser_launcher.is_running(name),
        }

    def options(self) -> dict:
        """Choices for the forms: engines, statuses, installed extensions, limits."""
        return {
            "statuses": list(STATUSES),
            "folders": self._c.profile_manager.list_folders(),
            "extensions": extensions.available(),
            "max_bulk": bulk.MAX_BULK,
            "warmup_counts": list(WARMUP_COUNTS),
            "backup_hours": list(BACKUP_HOURS),
            "backup_keep": list(BACKUP_KEEP),
        }

    def activity(self, name: str) -> list[dict]:
        return list(reversed(self._c.activity.entries(name)))

    # --- misc -----------------------------------------------------------------------

    def open_external(self, url: str) -> dict:
        if not url.startswith(("https://", "http://")):
            return _error(url)
        with contextlib.suppress(Exception):
            webbrowser.open(url)
        return {}
