"""Errors, limits and the URL, file and selector checks every action goes through."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import unquote, urlparse

from ....core.config import UPLOAD_DIRS, UPLOAD_EXTENSIONS

ALLOWED_SCHEMES = ("http", "https", "about")
MAX_FULL_PAGE_HEIGHT = 16_384
MAX_TEXT = 40_000
MAX_UPLOAD_FILES = 20
MAX_UPLOAD_BYTES = 512 * 1024 * 1024
MAX_PAUSE_MS = 60_000
# Never handed to a website even inside an allowed directory.
SECRET_SUFFIXES = (".kdbx", ".key", ".pem", ".p12", ".pfx", ".age", ".env", ".asc", ".gpg")
TOKEN_HEADER = "X-Control-Token"
MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
KEEP_DOWNLOADS = 50
KEEP_CONSOLE = 300
KEEP_NETWORK = 500
ASSET_TYPES = {"image", "font", "stylesheet", "media"}
TEXT_TYPES = ("text/", "application/json", "application/xml", "application/javascript")
TEXT_SUFFIXES = (".txt", ".log", ".json", ".csv", ".md", ".xml", ".html", ".htm", ".yaml", ".yml")
# A ref from snapshot(): "e12", "f1e3" inside an iframe, also "ref=e12".
_REF = re.compile(r"^(?:aria-ref=|ref=)?((?:f\d+)?e\d+)$")
_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class ControlError(Exception):
    pass


_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):(.*)$", re.S)


def _check_url(url: str) -> str:
    url = url.strip()
    # "%66ile:" or "java%73cript:" would miss _SCHEME and get https:// prepended;
    # decode a percent-encoded scheme and check it like any other.
    colon = url.find(":")
    slash = url.find("/")
    if colon != -1 and "%" in url[:colon] and (slash == -1 or colon < slash):
        decoded_scheme = unquote(url[:colon]).lower()
        if decoded_scheme not in ALLOWED_SCHEMES:
            raise ControlError(f"URL scheme '{decoded_scheme}' is not allowed")

    match = _SCHEME.match(url)
    # "localhost:8080/x" looks like a scheme but is host:port; bare hosts get https.
    if not match or re.match(r"\d+(/|$)", match.group(2)):
        url = "https://" + url
    try:
        parsed = urlparse(url)
        host = parsed.hostname
    except ValueError as e:  # e.g. an unclosed IPv6 bracket: "[::1"
        raise ControlError(f"Malformed URL: {e}") from e
    scheme = parsed.scheme.lower()
    if scheme in ("http", "https") and not host:
        # Older Python versions parse "https://[]" without raising.
        raise ControlError("Malformed URL: no host")
    if scheme not in ALLOWED_SCHEMES:
        # file:, view-source:, chrome: etc. would let a remote caller read
        # local files or browser internals through the snapshot.
        raise ControlError(f"URL scheme '{scheme}' is not allowed")
    if scheme == "about" and url.lower() != "about:blank":
        # about:config, about:logins etc. expose or change browser internals.
        raise ControlError("Only about:blank is allowed among about: pages")
    return url


def _check_files(
    paths: list[str],
    allowed_dirs: list[str] | None = None,
    allowed_extensions: set[str] | None = None,
) -> list[str]:
    """Resolve upload paths and refuse anything outside the allowed directories.

    An agent reading untrusted pages could be talked into uploading SSH keys or
    password databases, so hidden paths and key-like files are refused too.
    """
    if not paths:
        raise ControlError("No files given")
    if len(paths) > MAX_UPLOAD_FILES:
        raise ControlError(f"At most {MAX_UPLOAD_FILES} files per upload")
    roots = UPLOAD_DIRS if allowed_dirs is None else allowed_dirs
    extensions = UPLOAD_EXTENSIONS if allowed_extensions is None else allowed_extensions
    resolved = []
    for raw in paths:
        path = os.path.realpath(os.path.expanduser(raw))
        if not any(os.path.commonpath([path, root]) == root for root in roots):
            raise ControlError(
                f"'{raw}' is outside the upload directories ({os.pathsep.join(roots)}); "
                "set CLOUTFOX_UPLOAD_DIRS to allow more",
            )
        parts = path.split(os.sep)
        if any(part.startswith(".") for part in parts if part):
            raise ControlError(f"'{raw}' is a hidden path and cannot be uploaded")
        if path.lower().endswith(SECRET_SUFFIXES) or os.path.basename(path).startswith("id_"):
            raise ControlError(f"'{raw}' looks like a key or secret and cannot be uploaded")
        if os.path.splitext(path)[1].lower() not in extensions:
            raise ControlError(
                f"'{raw}' is not an allowed file type ({', '.join(sorted(extensions))}); "
                "set CLOUTFOX_UPLOAD_EXTENSIONS to allow more",
            )
        if not os.path.isfile(path):
            raise ControlError(f"'{raw}' is not a file")
        if os.path.getsize(path) > MAX_UPLOAD_BYTES:
            raise ControlError(f"'{raw}' is larger than {MAX_UPLOAD_BYTES // 1024 // 1024} MB")
        resolved.append(path)
    return resolved


def _target(selector: str) -> str:
    """A snapshot ref becomes Playwright's aria-ref selector; anything else stays."""
    match = _REF.match(selector.strip())
    return f"aria-ref={match.group(1)}" if match else selector


def _public(entries: Any, limit: int) -> list[dict[str, Any]]:
    items = list(entries)[-limit:] if limit > 0 else []
    return [{k: v for k, v in e.items() if not k.startswith("_")} for e in items]


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[:limit], True
