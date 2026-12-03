"""Profiles and folders: create, edit, delete, move, import and export."""

from __future__ import annotations

import pathlib

from ...core.strings import get_string
from ...models.profile import META_FIELDS
from ...services.browser import (
    chrome_prefetch,
    extensions,
)
from ...services.profile import bulk, importer
from ...utils.proxy_parser import mask_proxy
from ...utils.validation import (
    normalize_tags,
    validate_locale,
    validate_profile_name,
    validate_timezone,
)
from .common import (
    _error,
)


class ProfilesMixin:
    # --- profiles -----------------------------------------------------------------

    def profile_save(self, original: str | None, form: dict) -> dict | None:
        """Create (original is None) or edit a profile; None when saved."""
        form = {k: (v.strip() if isinstance(v, str) else v) for k, v in form.items()}
        if problem := self._validate_profile(form):
            return problem
        pm, bl = self._c.profile_manager, self._c.browser_launcher
        meta = {k: form.get(k, "") for k in META_FIELDS}
        meta["extensions"] = list(form.get("extensions") or [])
        name = form["name"]
        if original is None:
            engine = form.get("engine", "camoufox")
            if engine == "chrome" and (reason := chrome_prefetch.unsupported_reason()):
                return {
                    "field": "name",
                    "error": get_string("chrome_engine_unsupported", reason=reason),
                }
            if not pm.add_profile(
                name,
                form.get("proxy", ""),
                form.get("os_type", "windows"),
                form.get("timezone", ""),
                form.get("locale", ""),
                engine,
                **meta,
            ):
                return {"field": "name", "error": get_string("profile_exists")}
            self._log(get_string("created_profile", name=name))
            if engine == "chrome":
                chrome_prefetch.start(self._log)
        else:
            if name != original and bl.is_running(original):
                return {"field": "name", "error": get_string("stop_before_rename")}
            if not pm.update_profile(
                original,
                name,
                form.get("proxy", ""),
                form.get("os_type", "windows"),
                form.get("timezone", ""),
                form.get("locale", ""),
            ):
                return {"field": "name", "error": get_string("update_failed")}
            # Extensions that are not installed any more are kept as they were.
            installed = {e["id"] for e in extensions.available()}
            old = pm.profiles[name].extensions
            meta["extensions"] += [e for e in old if e not in installed]
            pm.set_meta(name, **meta)
            self._log(get_string("updated_profile", old=original, new=name))
        self._changed()
        return None

    def profile_delete(self, names: list[str]) -> dict:
        """Delete stopped profiles; a running one is never deleted (like the API)."""
        pm, bl = self._c.profile_manager, self._c.browser_launcher
        running = [n for n in names if bl.is_running(n)]
        if running:
            self._log(get_string("bulk_skip_running", count=len(running)))
        deleted = 0
        for name in names:
            if name not in running and pm.delete_profile(name):
                deleted += 1
                self._log(get_string("deleted_profile", name=name))
        self._changed()
        return {"deleted": deleted, "skipped": len(running)}

    def profile_clone(self, name: str, new_name: str) -> dict | None:
        new_name = new_name.strip()
        ok, message = validate_profile_name(new_name)
        if not ok:
            return _error(message)
        if not self._c.profile_manager.clone_profile(name, new_name):
            return _error(get_string("profile_exists"))
        self._log(get_string("cloned_profile", name=name, new=new_name))
        self._changed()
        return None

    # --- folders --------------------------------------------------------------------

    def folder_create(self, path: str) -> dict:
        ok, result = self._c.profile_manager.add_folder(path)
        if not ok:
            return _error(result)
        message = get_string("folder_created", name=result)
        self._log(message)
        self._changed()
        return {"message": message, "path": result}

    def folder_rename(self, path: str, new: str) -> dict:
        ok, result = self._c.profile_manager.rename_folder(path, new)
        if not ok:
            return _error(result)
        message = get_string("folder_renamed", old=path, name=result)
        self._log(message)
        self._changed()
        return {"message": message, "path": result}

    def folder_delete(self, path: str) -> dict:
        moved = self._c.profile_manager.delete_folder(path)
        message = get_string("folder_deleted", name=path, count=moved)
        self._log(message)
        self._changed()
        return {"message": message, "moved": moved}

    def profiles_move(self, names: list[str], folder: str) -> dict:
        moved, result = self._c.profile_manager.move_profiles(names, folder)
        if not moved and not result and names:
            return _error(get_string("profiles_none_moved"))
        message = get_string(
            "profiles_moved",
            count=moved,
            folder=result or get_string("folder_root"),
        )
        self._log(message)
        self._changed()
        return {"message": message, "moved": moved, "folder": result}

    def import_file_pick(self) -> dict:
        """Read another browser's export and show what it would create."""
        files = self._pick_open(("Profiles (*.csv *.tsv *.txt *.xlsx *.json)", "All files (*)"))
        if not files:
            return {"cancelled": True}
        path = pathlib.Path(files[0])
        try:
            if path.stat().st_size > importer.MAX_FILE_BYTES:
                return _error(get_string("import_too_large"))
            found = importer.load(path.name, path.read_bytes())
        except (importer.ProfileImportError, OSError) as e:
            return _error(e)
        self._import = (path.name, found)
        return {
            "file": path.name,
            "total": found.total,
            "count": len(found.rows),
            "cookies": found.with_cookies,
            "used": [
                {"field": get_string(f"import_field_{k}"), "column": v}
                for k, v in found.used.items()
            ],
            "ignored": found.ignored,
            "problems": found.problems,
            "sample": [
                {
                    "name": r["name"],
                    "proxy": mask_proxy(r["proxy"]),
                    "folder": r["folder"],
                    "tags": ", ".join(r["tags"]),
                    "cookies": bool(r["cookies"]),
                }
                for r in found.rows[:6]
            ],
        }

    def _import_file(self, form: dict, engine: str) -> dict:
        if self._import is None:
            return _error(get_string("import_file_none"))
        filename, found = self._import
        if not found.rows:
            return _error(get_string("import_file_empty"))
        os_type = form.get("os_type", "windows")
        if os_type not in importer.OS_TYPES:
            os_type = "windows"
        created, skipped = importer.create(self._c.profile_manager, found.rows, os_type, engine)
        message = get_string(
            "import_file_created", file=filename, created=len(created), skipped=len(skipped)
        )
        self._log(message)
        later = importer.import_cookies_later(
            self._c.profile_manager, self._c.browser_launcher, found.rows, created, self._log
        )
        if later is not None:
            pending = sum(1 for r in found.rows if r["cookies"] and r["name"] in set(created))
            self._log(get_string("import_cookies_started", count=pending))
        self._import = None
        if created and engine == "chrome":
            chrome_prefetch.start(self._log)
        self._changed()
        return {"message": message, "created": len(created)}

    def bulk_create(self, form: dict) -> dict:
        engine = form.get("engine", "camoufox")
        if engine == "chrome" and (reason := chrome_prefetch.unsupported_reason()):
            return _error(get_string("chrome_engine_unsupported", reason=reason))
        if form.get("mode") == "file":
            return self._import_file(form, engine)
        tz, loc = (form.get("timezone") or "").strip(), (form.get("locale") or "").strip()
        try:
            if form.get("mode") == "list":
                rows = bulk.parse_profile_list(form.get("text", ""))
            else:
                for validate, value in ((validate_timezone, tz), (validate_locale, loc)):
                    ok, message = validate(value)
                    if not ok:
                        return _error(message)
                try:
                    count, start = int(form.get("count") or 0), int(form.get("start") or 1)
                except (TypeError, ValueError):
                    return _error(get_string("bulk_count_range", max=bulk.MAX_BULK))
                names = bulk.expand_names(form.get("pattern", ""), count, start)
                proxies = bulk.assign_proxies(
                    len(names),
                    bulk.parse_lines(form.get("proxies", "")),
                    form.get("proxy_mode", "order"),
                )
                rows = [
                    {"name": n, "proxy": p, "tags": form.get("tags", ""), "notes": ""}
                    for n, p in zip(names, proxies, strict=True)
                ]
        except bulk.BulkError as e:
            return _error(e)
        if not rows:
            return _error(get_string("bulk_nothing"))
        pm = self._c.profile_manager
        created = skipped = 0
        pattern = form.get("mode") != "list"
        for row in rows:
            ok = pm.add_profile(
                row["name"],
                row["proxy"],
                form.get("os_type", "windows"),
                tz if pattern else None,
                loc if pattern else None,
                engine,
                tags=row["tags"],
                notes=row["notes"],
                status=form.get("status", "") if pattern else "",
            )
            created += ok
            skipped += not ok
        message = get_string("bulk_created", created=created, skipped=skipped)
        self._log(message)
        if created and engine == "chrome":
            chrome_prefetch.start(self._log)
        self._changed()
        return {"message": message, "created": created}

    def bulk_edit(self, names: list[str], form: dict) -> dict:
        pm = self._c.profile_manager
        profiles = [p for n in names if (p := pm.profiles.get(n))]
        if form.get("direct"):
            proxy_lines: list[str] | None = []
        else:
            proxy_lines = bulk.parse_lines(form.get("proxies", "")) or None
        if proxy_lines is not None:
            try:
                proxies = bulk.assign_proxies(
                    len(profiles), proxy_lines, form.get("proxy_mode", "order")
                )
            except bulk.BulkError as e:
                return _error(e)
            for p, proxy in zip(profiles, proxies, strict=True):
                pm.update_profile(p.name, p.name, proxy, p.os_type, p.timezone, p.locale)
        add = normalize_tags(form.get("add_tags", ""))
        remove = set(normalize_tags(form.get("remove_tags", "")))
        status = form.get("status")
        for p in profiles:
            meta: dict = {}
            if add or remove:
                meta["tags"] = [t for t in p.tags if t not in remove] + [
                    t for t in add if t not in p.tags
                ]
            if status is not None:
                meta["status"] = status
            if meta:
                pm.set_meta(p.name, **meta)
        if (folder := form.get("folder")) is not None:
            pm.move_profiles([p.name for p in profiles], folder)
        message = get_string("bulk_edited", count=len(profiles))
        self._log(message)
        self._changed()
        return {"message": message}

    def import_profiles(self) -> dict:
        files = self._pick_open(("ZIP (*.zip)",), multiple=True)
        ok_count = 0
        for path in files:
            success, result = self._c.profile_manager.import_profile(path)
            if success:
                ok_count += 1
                self._log(get_string("import_success") + f": {result}")
            else:
                self._log(get_string("import_error", error=result))
        if ok_count:
            self._changed()
        return {"picked": len(files), "imported": ok_count}

    def export_profiles(self, names: list[str], include_data: bool) -> dict:
        folder = self._pick_folder()
        if not folder:
            return {"cancelled": True}
        done = 0
        for name in names:
            success, result = self._c.profile_manager.export_profile(name, folder, include_data)
            if success:
                done += 1
                self._log(get_string("export_success") + f": {result}")
            else:
                self._log(get_string("export_error", error=result))
        return {"exported": done, "folder": folder}
