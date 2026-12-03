"""Profiles from another anti-detect browser's export.

Takes what AdsPower, Dolphin Anty, GoLogin, Multilogin and similar tools give
when they export a profile list: a table (CSV, TSV or a text file with a header
row, or an Excel .xlsx) or JSON (a list of objects, or one under "profiles" or
"data"). Columns are matched by their usual names in those tools; anything else
is listed as ignored. Fingerprint settings (user agent, screen, WebGL) are left
out on purpose: each CloutFox profile gets its own consistent fingerprint.
Account logins and passwords are left out too, since they would be stored as
plain text in the profile list.
"""

from __future__ import annotations

import csv
import io
import json
import re
import threading
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree

from ...core.strings import get_string
from ...utils.proxy_parser import normalize_proxy
from ...utils.validation import (
    MAX_NOTES_LENGTH,
    normalize_folder,
    normalize_tags,
    normalize_urls,
    validate_folder_path,
    validate_profile_name,
    validate_proxy_format,
)
from ..browser.cookies import CookieError, import_cookies, parse_cookies
from .bulk import MAX_BULK

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_XLSX_BYTES = 256 * 1024 * 1024
MAX_XLSX_FILES = 2_000
OS_TYPES = ("windows", "macos", "linux")
_INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')

# Header (lowercase, spaces and dashes as underscores) -> CloutFox field.
_COLUMNS = {
    "name": (
        "name",
        "profile_name",
        "profile",
        "profile_title",
        "title",
        "browser_name",
        "имя",
        "название",
        "профиль",
    ),
    "proxy": ("proxy", "proxy_string", "proxies", "прокси"),
    "proxy_type": ("proxytype", "proxy_type", "proxy_protocol", "proxy_scheme", "protocol"),
    "proxy_host": ("proxy_host", "proxy_ip", "proxy_address", "proxy_server", "host"),
    "proxy_port": ("proxy_port", "port"),
    "proxy_user": ("proxy_user", "proxy_username", "proxy_login"),
    "proxy_pass": ("proxy_pass", "proxy_password"),
    "cookies": ("cookie", "cookies", "куки"),
    "tags": ("tags", "tag", "labels", "label", "теги", "метки"),
    "folder": ("group", "group_name", "groups", "folder", "folder_name", "папка", "группа"),
    "notes": (
        "notes",
        "note",
        "remark",
        "remarks",
        "comment",
        "comments",
        "description",
        "заметка",
        "заметки",
    ),
    "os": ("os", "os_type", "operating_system", "system", "platform", "ос"),
    "start_urls": (
        "tabs",
        "start_url",
        "start_urls",
        "startup_urls",
        "start_pages",
        "start_page",
        "homepage",
    ),
}
_HEADER_TO_FIELD = {h: f for f, headers in _COLUMNS.items() for h in headers}
_NO_PROXY = {"", "noproxy", "no_proxy", "none", "direct", "without", "local", "no"}
_SCHEMES = {
    "http": "http",
    "https": "https",
    "socks5": "socks5",
    "socks": "socks5",
    "socks5h": "socks5",
    "socks4": "socks4",
}


class ProfileImportError(Exception):
    """The file cannot be read as a profile list."""


@dataclass
class Plan:
    rows: list[dict[str, Any]] = field(default_factory=list)
    used: dict[str, str] = field(default_factory=dict)
    ignored: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    total: int = 0

    @property
    def with_cookies(self) -> int:
        return sum(1 for r in self.rows if r["cookies"])


def _key(header: object) -> str:
    return re.sub(r"[\s\-.]+", "_", str(header or "").strip().lower()).strip("_")


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


# --- reading ----------------------------------------------------------------------


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _read_table(text: str) -> list[dict[str, str]]:
    sample = text[:20_000]
    try:
        dialect = csv.Sniffer().sniff(sample.split("\n", 1)[0] or sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = "\t" if "\t" in sample else ","
    csv.field_size_limit(MAX_FILE_BYTES)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    lines = [row for row in reader if any(cell.strip() for cell in row)]
    if not lines:
        return []
    header = lines[0]
    return [
        dict(zip(header, row + [""] * (len(header) - len(row)), strict=False)) for row in lines[1:]
    ]


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _xml(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    data = archive.read(name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ProfileImportError(get_string("import_bad_xlsx"))
    return ElementTree.fromstring(data)


def _column_index(ref: str) -> int:
    index = 0
    for ch in ref:
        if not ch.isalpha():
            break
        index = index * 26 + (ord(ch.upper()) - 64)
    return index - 1


def _first_sheet(archive: zipfile.ZipFile) -> str:
    workbook = _xml(archive, "xl/workbook.xml")
    sheet = workbook.find("m:sheets/m:sheet", _NS)
    if sheet is None:
        raise ProfileImportError(get_string("import_bad_xlsx"))
    rel_id = sheet.get(_REL_NS)
    rels = _xml(archive, "xl/_rels/workbook.xml.rels")
    for rel in rels:
        if rel.get("Id") == rel_id:
            target = rel.get("Target", "").lstrip("/")
            return target if target.startswith("xl/") else "xl/" + target
    return "xl/worksheets/sheet1.xml"


def _read_xlsx(data: bytes) -> list[dict[str, str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ProfileImportError(get_string("import_bad_xlsx")) from e
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_XLSX_FILES or sum(i.file_size for i in infos) > MAX_XLSX_BYTES:
            raise ProfileImportError(get_string("import_too_large"))
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = _xml(archive, "xl/sharedStrings.xml")
            for item in root.findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in item.iter(f"{{{_NS['m']}}}t")))
        try:
            sheet = _xml(archive, _first_sheet(archive))
        except KeyError as e:
            raise ProfileImportError(get_string("import_bad_xlsx")) from e
    table: list[list[str]] = []
    for row in sheet.iter(f"{{{_NS['m']}}}row"):
        cells: dict[int, str] = {}
        for position, cell in enumerate(row.findall("m:c", _NS)):
            ref = cell.get("r") or ""
            index = _column_index(ref) if ref else position
            kind = cell.get("t")
            if kind == "inlineStr":
                value = "".join(t.text or "" for t in cell.iter(f"{{{_NS['m']}}}t"))
            else:
                raw = cell.findtext("m:v", default="", namespaces=_NS)
                if kind == "s":
                    value = shared[int(raw)] if raw.isdigit() and int(raw) < len(shared) else ""
                elif kind == "b":
                    value = "true" if raw == "1" else "false"
                else:
                    value = raw
                    if re.fullmatch(r"-?\d+\.0", value):
                        value = value[:-2]
            cells[index] = value
        if cells and any(v.strip() for v in cells.values()):
            width = max(cells) + 1
            table.append([cells.get(i, "") for i in range(width)])
    if not table:
        return []
    header = table[0]
    return [{h: (r[i] if i < len(r) else "") for i, h in enumerate(header) if h} for r in table[1:]]


def _flatten(item: dict[str, Any]) -> dict[str, Any]:
    """Nested JSON (Dolphin-like proxy objects, notes objects) as flat columns."""
    out: dict[str, Any] = {}
    for key, value in item.items():
        k = _key(key)
        if k == "proxy" and isinstance(value, dict):
            proxy = {_key(a): b for a, b in value.items()}
            out["proxy_type"] = proxy.get("type") or proxy.get("protocol") or ""
            out["proxy_host"] = proxy.get("host") or proxy.get("ip") or proxy.get("server") or ""
            out["proxy_port"] = proxy.get("port") or ""
            out["proxy_user"] = (
                proxy.get("login") or proxy.get("username") or proxy.get("user") or ""
            )
            out["proxy_pass"] = proxy.get("password") or proxy.get("pass") or ""
        elif k in ("notes", "note") and isinstance(value, dict):
            out[k] = value.get("content") or value.get("text") or ""
        elif k in ("tags", "labels") and isinstance(value, list):
            out[k] = ",".join(
                str(t.get("name", "")) if isinstance(t, dict) else str(t) for t in value
            )
        elif k in ("cookie", "cookies") and isinstance(value, list | dict):
            out[k] = json.dumps(value)
        elif isinstance(value, dict | list):
            out[k] = value
        else:
            out[k] = value
    return out


def _read_json(text: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ProfileImportError(get_string("import_bad_json", error=e)) from e
    if isinstance(data, dict):
        for key in ("profiles", "data", "items", "browser_profiles"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    if not isinstance(data, list):
        raise ProfileImportError(get_string("import_bad_json", error="[]"))
    first = next((item for item in data if isinstance(item, dict)), None)
    if first is not None and "domain" in first and "value" in first and "proxy" not in first:
        raise ProfileImportError(get_string("import_cookie_file"))
    return [_flatten(item) for item in data if isinstance(item, dict)]


def read_records(filename: str, data: bytes) -> list[dict[str, Any]]:
    if len(data) > MAX_FILE_BYTES:
        raise ProfileImportError(get_string("import_too_large"))
    lower = filename.lower()
    if lower.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        try:
            return _read_xlsx(data)
        except (KeyError, ValueError, ElementTree.ParseError) as e:
            raise ProfileImportError(get_string("import_bad_xlsx")) from e
    text = _decode(data)
    if lower.endswith(".json") or text.lstrip().startswith(("[", "{")):
        return _read_json(text)
    return _read_table(text)


# --- mapping ----------------------------------------------------------------------


def _safe_name(raw: str) -> str:
    name = _INVALID_NAME.sub("_", raw).strip()
    name = name.strip(".") or ""
    return name[:64].strip()


def _os(value: str) -> str | None:
    v = value.lower()
    if v.startswith("win"):
        return "windows"
    if v.startswith(("mac", "os x", "osx", "darwin", "apple")):
        return "macos"
    if v.startswith(("linux", "ubuntu", "debian", "fedora")):
        return "linux"
    return None


def _proxy(values: dict[str, str]) -> tuple[str, str | None]:
    """(proxy, problem). An empty proxy with no problem means no proxy."""
    kind = values.get("proxy_type", "").strip().lower()
    if kind in _NO_PROXY - {""}:
        return "", None
    raw = values.get("proxy", "").strip()
    host = values.get("proxy_host", "").strip()
    if not raw and host:
        port = values.get("proxy_port", "").strip()
        user = values.get("proxy_user", "").strip()
        password = values.get("proxy_pass", "").strip()
        raw = f"{host}:{port}:{user}:{password}" if user and password else f"{host}:{port}"
    if not raw:
        return "", None
    if kind and kind not in _SCHEMES:
        return "", get_string("import_proxy_type", type=kind)
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
        scheme = _SCHEMES.get(scheme.lower())
        if scheme is None:
            return "", get_string("import_proxy_type", type=raw.split("://", 1)[0])
        raw = f"{scheme}://{rest}"
    elif kind:
        raw = f"{_SCHEMES[kind]}://{raw}"
    proxy = normalize_proxy(raw)
    ok, message = validate_proxy_format(proxy)
    return (proxy, None) if ok else ("", message)


def plan(records: list[dict[str, Any]]) -> Plan:
    """What would be created from the records, with what was left out and why."""
    result = Plan(total=len(records))
    headers: list[str] = []
    for record in records:
        for header in record:
            if header not in headers:
                headers.append(header)
    for header in headers:
        target = _HEADER_TO_FIELD.get(_key(header))
        if target and target not in result.used:
            result.used[target] = str(header)
        elif str(header).strip():
            result.ignored.append(str(header))
    by_field = dict(result.used)
    if len(records) > MAX_BULK:
        result.problems.append(get_string("import_only_first", max=MAX_BULK, total=len(records)))
        records = records[:MAX_BULK]
    seen: set[str] = set()
    for number, record in enumerate(records, 1):
        values = {f: _text(record.get(h)) for f, h in by_field.items()}
        name = _safe_name(values.get("name", "")) or f"import-{number:03d}"
        ok, message = validate_profile_name(name)
        if not ok:
            result.problems.append(get_string("import_row_skipped", row=number, error=message))
            continue
        if name.casefold() in seen:
            result.problems.append(get_string("import_row_twice", row=number, name=name))
            continue
        seen.add(name.casefold())
        proxy, problem = _proxy(values)
        if problem:
            result.problems.append(
                get_string("import_row_no_proxy", row=number, name=name, error=problem)
            )
        cookies_text = values.get("cookies", "")
        cookies_ok = ""
        if cookies_text:
            try:
                if parse_cookies(cookies_text):
                    cookies_ok = cookies_text
                else:
                    result.problems.append(
                        get_string(
                            "import_row_cookies",
                            row=number,
                            name=name,
                            error=get_string("import_cookies_none"),
                        )
                    )
            except CookieError as e:
                result.problems.append(
                    get_string("import_row_cookies", row=number, name=name, error=e)
                )
        folder = normalize_folder(values.get("folder", "").replace("\\", "/"))
        if folder and not validate_folder_path(folder)[0]:
            folder = ""
        os_value = values.get("os", "")
        result.rows.append(
            {
                "name": name,
                "proxy": proxy,
                "tags": normalize_tags(values.get("tags", "")),
                "notes": values.get("notes", "")[:MAX_NOTES_LENGTH],
                "folder": folder,
                "os_type": _os(os_value) if os_value else None,
                "start_urls": normalize_urls(re.split(r"[\s,;]+", values.get("start_urls", ""))),
                "cookies": cookies_ok,
            }
        )
    return result


def load(filename: str, data: bytes) -> Plan:
    return plan(read_records(filename, data))


def create(
    pm: Any, rows: list[dict[str, Any]], os_type: str, engine: str
) -> tuple[list[str], list[str]]:
    """Create the planned profiles; names that already exist are skipped."""
    created: list[str] = []
    skipped: list[str] = []
    for row in rows:
        ok = pm.add_profile(
            row["name"],
            row["proxy"],
            row["os_type"] or os_type,
            engine=engine,
            tags=row["tags"],
            notes=row["notes"],
            folder=row["folder"],
            start_urls=row["start_urls"],
        )
        (created if ok else skipped).append(row["name"])
    return created, skipped


def import_cookies_later(
    pm: Any,
    bl: Any,
    rows: list[dict[str, Any]],
    created: list[str],
    log: Callable[[str], None],
) -> threading.Thread | None:
    """Put the planned cookies into the new profiles one by one in the background:
    each one opens the profile's browser headless for a moment."""
    names = set(created)
    todo = [r for r in rows if r["cookies"] and r["name"] in names]
    if not todo:
        return None

    def work() -> None:
        for row in todo:
            profile = pm.profiles.get(row["name"])
            if profile is None:
                continue
            try:
                with bl.exclusive(profile.name) as path:
                    count = import_cookies(
                        profile.name,
                        profile.os_type,
                        row["cookies"],
                        profile.engine,
                        profile_dir=path,
                    )
                log(get_string("cookie_imported", name=profile.name, count=count))
            except Exception as e:
                log(get_string("cookie_error", name=profile.name, error=e))

    thread = threading.Thread(target=work, name="import-cookies", daemon=True)
    thread.start()
    return thread
