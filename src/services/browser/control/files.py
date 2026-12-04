"""Where downloads go and how they are named."""

from __future__ import annotations

import mimetypes
import os
import shutil
from urllib.parse import unquote, urlparse

from ....core.config import DOWNLOAD_DIR
from ....utils.fs import make_private
from .common import (
    _UNSAFE_NAME,
    TEXT_SUFFIXES,
    TEXT_TYPES,
    ControlError,
    _truncate,
)

RESERVE_BYTES = 512 * 1024 * 1024


def download_dir_for(profile_name: str) -> str:
    return os.path.join(os.path.realpath(os.path.expanduser(DOWNLOAD_DIR)), profile_name)


def _safe_name(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/"))
    name = _UNSAFE_NAME.sub("_", name).strip(" .")
    return name[:180] or "download"


def _reserve(directory: str, name: str) -> str:
    """Create an empty file under a free name, so two downloads never share one."""
    os.makedirs(directory, mode=0o700, exist_ok=True)
    make_private(directory)
    if shutil.disk_usage(directory).free < RESERVE_BYTES:
        raise ControlError("not enough free disk space for another download")
    stem, ext = os.path.splitext(name)
    for n in range(1000):
        path = os.path.join(directory, name if n == 0 else f"{stem} ({n}){ext}")
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            return path
        except FileExistsError:
            continue
    raise ControlError(f"No free file name for '{name}' in {directory}")


def _name_from(url: str, content_type: str) -> str:
    base = os.path.basename(urlparse(url).path) or "download"
    if not os.path.splitext(base)[1]:
        ext = mimetypes.guess_extension(content_type.split(";")[0].strip()) or ""
        base += ext
    return _safe_name(unquote(base))


def _is_text(content_type: str, path: str) -> bool:
    return content_type.lower().startswith(TEXT_TYPES) or path.lower().endswith(TEXT_SUFFIXES)


def _read_text(path: str, limit: int) -> tuple[str, bool]:
    with open(path, "rb") as f:
        raw = f.read(limit * 4 + 4)
    return _truncate(raw.decode("utf-8", errors="replace"), limit)
