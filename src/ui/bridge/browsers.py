"""Browsers: launch and stop, checks, cookies and fingerprint, WireGuard."""

from __future__ import annotations

import os
import pathlib
from collections.abc import Callable
from typing import Any

from ...core.config import DATA_DIR
from ...core.strings import get_string
from ...models.profile import Profile
from ...services.browser import (
    cookies,
    fingerprint,
    probe,
    warmup,
    wireguard,
)
from ...services.browser.launcher import BrowserControlError, ProfileBusyError
from ...services.proxy.geo_check import check_geo
from ...services.proxy.rotate import rotate_ip
from ...utils.validation import (
    validate_locale,
    validate_proxy_format,
    validate_timezone,
)
from .. import attention
from ..runtime import launch_or_stop
from .common import (
    _COOKIE_EXT,
    _error,
    _geo_report,
)


class BrowsersMixin:
    # --- browsers -----------------------------------------------------------------

    def launch(self, name: str) -> dict:
        """Start or stop; a profile that needs its password says so first."""
        c = self._c
        bl = c.browser_launcher
        if not bl.is_running(name) and c.profile_data.needs_password(name):
            return {"needs_password": True}
        launch_or_stop(name, c.profile_manager, bl, self._rt, self._log)
        return {}

    def launch_many(self, names: list[str]) -> dict:
        c = self._c
        bl, data = c.browser_launcher, c.profile_data
        # A password prompt per profile would interrupt the whole batch.
        locked = [n for n in names if data.needs_password(n)]
        if locked:
            self._log(get_string("bulk_skip_locked", count=len(locked)))
        started = 0
        for name in names:
            if name in locked or bl.is_running(name) or self._rt.is_loading(name):
                continue
            launch_or_stop(name, c.profile_manager, bl, self._rt, self._log)
            started += 1
        return {"started": started, "skipped": len(locked)}

    def stop_many(self, names: list[str]) -> dict:
        bl = self._c.browser_launcher
        stopped = 0
        for name in names:
            if bl.is_running(name):
                launch_or_stop(name, self._c.profile_manager, bl, self._rt, self._log)
                stopped += 1
        return {"stopped": stopped}

    def warmup_info(self) -> dict:
        s = self._c.settings.current
        return {"count": s.warmup_count, "shared": len(s.warmup_sites)}

    def warmup(self, names: list[str], own: str, count: int) -> dict:
        """Launch each stopped profile with its own random sample of sites."""
        c = self._c
        lines = [line.strip() for line in (own or "").splitlines() if line.strip()]
        if bad := [line for line in lines if warmup.normalize(line) is None]:
            return _error(get_string("warmup_bad_site", site=bad[0][:80]))
        if not lines and not c.settings.current.warmup_sites:
            return _error(get_string("warmup_no_sites"))
        bl, data = c.browser_launcher, c.profile_data
        todo = []
        for name in names:
            if bl.is_running(name):
                self._log(get_string("warmup_skip_running", name=name))
            else:
                todo.append(name)
        if len(todo) > 1 and (locked := [n for n in todo if data.needs_password(n)]):
            self._log(get_string("bulk_skip_locked", count=len(locked)))
            todo = [n for n in todo if n not in locked]
        if len(todo) == 1 and data.needs_password(todo[0]):
            return {"needs_password": todo[0]}
        for name in todo:
            urls = c.warmup_sites(lines or None, int(count))
            if not urls:
                return _error(get_string("warmup_no_sites"))
            self._log(get_string("warmup_started", name=name, count=len(urls)))
            launch_or_stop(
                name,
                c.profile_manager,
                bl,
                self._rt,
                self._log,
                extra=warmup.options(urls),
            )
        return {"started": len(todo)}

    def rotate(self, name: str) -> dict:
        profile = self._c.profile_manager.profiles.get(name)
        if not profile or not profile.proxy_rotate_url:
            return _error(name)
        self._log(get_string("rotating_ip", name=name))
        ok, reply = rotate_ip(profile.proxy_rotate_url)
        message = get_string("rotate_ok" if ok else "rotate_failed", name=name, reply=reply)
        self._log(message)
        return {"message": message} if ok else _error(message)

    def show_browser(self, name: str) -> dict:
        try:
            self._c.browser_launcher.control(name, "bring_to_front", record=False)
        except Exception as e:
            message = get_string("help_show_failed", name=name, error=e)
            self._log(message)
            return _error(message)
        return {}

    def answer_help(self, request_id: str, done: bool) -> dict:
        human = self._c.human_requests
        request = human.get(request_id)
        if request is None:
            return {}
        human.answer(request_id, done)
        key = "help_answered_done" if done else "help_answered_declined"
        self._log(get_string(key, name=request.profile))
        if not human.pending() and self._window is not None:
            attention.release_window(self._window)
        self._changed()
        return {}

    # --- checks -------------------------------------------------------------------

    def check_proxy(self, proxy: str) -> dict:
        proxy = proxy.strip()
        if not proxy:
            return _error(get_string("enter_proxy_to_check"))
        ok, message = self._c.proxy_service.check_proxy_sync(proxy)
        return {"ok": ok, "message": message}

    def check_geo(self, proxy: str, timezone: str, locale: str) -> dict:
        proxy, timezone, locale = proxy.strip(), timezone.strip(), locale.strip()
        for validate, value in (
            (validate_proxy_format, proxy),
            (validate_timezone, timezone),
            (validate_locale, locale),
        ):
            ok, message = validate(value)
            if not ok:
                return _error(message)
        try:
            return _geo_report(check_geo(proxy or None, timezone or None, locale or None))
        except Exception as e:
            return _error(get_string("geo_check_failed", error=e))

    # --- cookies and fingerprint ----------------------------------------------------

    def _stopped_profile(self, name: str, stop_key: str) -> Profile | dict:
        profile = self._c.profile_manager.profiles.get(name)
        if profile is None:
            return _error(name)
        if self._c.browser_launcher.is_running(name):
            message = get_string(stop_key, name=name)
            self._log(message)
            return _error(message)
        return profile

    def cookies_info(self, name: str) -> dict:
        path = self._c.profile_data.path(name)
        if path is None:
            return {"fingerprint": get_string("encrypted_short")}
        info = fingerprint.summary(str(path))
        line = (
            get_string(
                "fingerprint_current",
                platform=info["platform"],
                screen=info["screen"],
                cores=info["hardware_concurrency"],
            )
            if info
            else get_string("fingerprint_none")
        )
        return {"fingerprint": line}

    def _cookie_work(self, profile: Profile, fn: Callable, arg: object) -> Any:
        bl = self._c.browser_launcher
        with bl.exclusive(profile.name) as path:
            return fn(profile.name, profile.os_type, arg, engine=profile.engine, profile_dir=path)

    def _cookies_export(self, profile: Profile, fmt: str) -> tuple[str, int]:
        bl = self._c.browser_launcher
        if bl.is_running(profile.name):
            found = bl.control(profile.name, "cookies", {}, record=False)["cookies"]
            return cookies.format_cookies(found, fmt)
        return self._cookie_work(profile, cookies.export_cookies, fmt)

    def _cookies_import(self, profile: Profile, text: str) -> int:
        bl = self._c.browser_launcher
        if bl.is_running(profile.name):
            parsed = cookies.parse_cookies(text)
            if not parsed:
                raise cookies.CookieError("No valid cookies found in the input")
            params = {"cookies": parsed}
            return bl.control(profile.name, "add_cookies", params, record=False)["imported"]
        return self._cookie_work(profile, cookies.import_cookies, text)

    def cookies_export(self, name: str, fmt: str) -> dict:
        profile = self._c.profile_manager.profiles.get(name)
        if profile is None:
            return _error(name)
        ext = _COOKIE_EXT.get(fmt, "json")
        path = self._pick_save(f"{name}_cookies.{ext}", (f"{ext.upper()} (*.{ext})",))
        if not path:
            return {"cancelled": True}
        self._log(get_string("cookie_working", name=name))
        try:
            text, count = self._cookies_export(profile, fmt)
            pathlib.Path(path).write_text(text, encoding="utf-8")
        except (cookies.CookieError, OSError, ProfileBusyError, BrowserControlError) as e:
            message = get_string("cookie_error", name=name, error=e)
            self._log(message)
            return _error(message)
        message = get_string("cookie_exported", name=name, count=count, path=path)
        self._log(message)
        return {"message": message}

    def cookies_import(self, name: str) -> dict:
        profile = self._c.profile_manager.profiles.get(name)
        if profile is None:
            return _error(name)
        files = self._pick_open(("Cookies (*.json *.txt)",))
        if not files:
            return {"cancelled": True}
        self._log(get_string("cookie_working", name=name))
        try:
            text = pathlib.Path(files[0]).read_text(encoding="utf-8-sig")
            count = self._cookies_import(profile, text)
        except (
            cookies.CookieError,
            OSError,
            UnicodeDecodeError,
            ProfileBusyError,
            BrowserControlError,
        ) as e:
            message = get_string("cookie_error", name=name, error=e)
            self._log(message)
            return _error(message)
        message = get_string("cookie_imported", name=name, count=count)
        self._log(message)
        return {"message": message}

    def fingerprint_check(self, name: str) -> dict:
        """Probe the running browser and check it against the profile and its exit IP."""
        profile = self._c.profile_manager.profiles.get(name)
        if profile is None:
            return _error(name)
        if not self._c.browser_launcher.is_running(name):
            return _error(get_string("fpcheck_running_only", name=name))
        try:
            result = probe.run(self._c.browser_launcher, profile)
        except BrowserControlError as e:
            return _error(e)
        result.pop("probe", None)
        return result

    def fingerprint_test_page(self, name: str, page: str) -> dict:
        url = probe.TEST_PAGES.get(page)
        if url is None or not self._c.browser_launcher.is_running(name):
            return _error(get_string("fpcheck_running_only", name=name))
        try:
            self._c.browser_launcher.control(name, "tab_new", {"url": url}, record=False)
        except BrowserControlError as e:
            return _error(e)
        message = get_string("fpcheck_opened", name=name, page=url)
        self._log(message)
        return {"message": message}

    def fingerprint_reset(self, name: str) -> dict:
        profile = self._stopped_profile(name, "fingerprint_stop_first")
        if isinstance(profile, dict):
            return profile
        try:
            with self._c.browser_launcher.exclusive(name) as path:
                fingerprint.reset(path or os.path.join(DATA_DIR, name))
        except ProfileBusyError as e:
            message = get_string("cookie_error", name=name, error=e)
            self._log(message)
            return _error(message)
        message = get_string("fingerprint_was_reset", name=name)
        self._log(message)
        self._changed()
        return {"message": message}

    # --- WireGuard ----------------------------------------------------------------

    def wireguard_load(self) -> dict:
        files = self._pick_open(("WireGuard (*.conf *.txt)",))
        if not files:
            return {"cancelled": True}
        path = pathlib.Path(files[0])
        try:
            if path.stat().st_size > wireguard.MAX_CONF_BYTES:
                raise wireguard.WireGuardError(get_string("wireguard_too_big"))
            return {"text": path.read_text(encoding="utf-8-sig")}
        except (OSError, UnicodeDecodeError, wireguard.WireGuardError) as e:
            return _error(get_string("wireguard_error", error=e))

    def wireguard_check(self, name: str, text: str) -> dict:
        profile = self._c.profile_manager.profiles.get(name)
        if profile is None:
            return _error(name)
        text = text.strip()
        try:
            if text:
                wireguard.parse(text)
        except wireguard.WireGuardError as e:
            return _error(get_string("wireguard_error", error=e))
        if not text and not profile.wireguard:
            return _error(get_string("wireguard_none"))
        bl = self._c.browser_launcher
        try:
            source = wireguard.tunnel(text, self._log) if text else bl.wireguard_proxy(name)
            with source as proxy:
                return _geo_report(check_geo(proxy, profile.timezone, profile.locale))
        except Exception as e:
            return _error(get_string("geo_check_failed", error=e))

    def wireguard_save(self, name: str, text: str | None) -> dict:
        profile = self._stopped_profile(name, "wireguard_stop_first")
        if isinstance(profile, dict):
            return profile
        if text is not None:
            text = text.strip()
            if not text:
                return {}
            try:
                wireguard.parse(text)
            except wireguard.WireGuardError as e:
                return _error(get_string("wireguard_error", error=e))
        c = self._c
        try:
            endpoint = wireguard.configure(
                c.browser_launcher, c.profile_manager, name, text, self._log
            )
        except Exception as e:
            message = get_string("wireguard_error", error=e)
            self._log(message)
            return _error(message)
        key = "wireguard_saved" if endpoint else "wireguard_removed"
        message = get_string(key, name=name, endpoint=endpoint or "")
        self._log(message)
        self._changed()
        return {"message": message}
