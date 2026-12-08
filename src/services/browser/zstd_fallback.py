"""fpgen without indexed_zstd, for machines that refuse to load it.

Camoufox generates fingerprints with fpgen, which reads its value table through
indexed_zstd, a small native module. Windows Smart App Control and other
application control policies block native modules that have no reputation, and
indexed_zstd has little: the import fails with "DLL load failed" and no Camoufox
profile can start.

fpgen already loads zstandard for its other files, and every lookup reads the
table front to back (single lookups open it afresh, lists are sorted by offset),
so a zstandard stream that seeks forward does the same work at the same speed.
"""

from __future__ import annotations

import sys
import types
from typing import Any

from ...core.logging import get_logger

logger = get_logger("browser.zstd_fallback")


class IndexedZstdFile:
    """The part of indexed_zstd.IndexedZstdFile that fpgen uses."""

    def __init__(self, path: str) -> None:
        self._path = str(path)
        self._raw: Any = None
        self._reader: Any = None
        self._open()

    def _open(self) -> None:
        import zstandard

        self._raw = open(self._path, "rb")  # noqa: SIM115
        self._reader = zstandard.ZstdDecompressor().stream_reader(self._raw)

    def seek(self, offset: int, whence: int = 0) -> int:
        if whence != 0:
            raise ValueError("only absolute seeks are supported")
        if offset < self._reader.tell():
            self.close()
            self._open()
        self._reader.seek(offset)
        return offset

    def tell(self) -> int:
        return self._reader.tell()

    def read(self, size: int = -1) -> bytes:
        return self._reader.read(size)

    def close(self) -> None:
        if self._reader is not None:
            self._reader.close()
            self._reader = None
        if self._raw is not None:
            self._raw.close()
            self._raw = None

    def __enter__(self) -> IndexedZstdFile:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def install() -> bool:
    """Put the stand-in in place when indexed_zstd will not load. True if it did."""
    if "indexed_zstd" in sys.modules:
        return False
    try:
        import indexed_zstd  # noqa: F401
    except (ImportError, OSError) as e:
        module = types.ModuleType("indexed_zstd")
        module.IndexedZstdFile = IndexedZstdFile  # type: ignore[attr-defined]
        sys.modules["indexed_zstd"] = module
        logger.info("indexed_zstd did not load (%s), reading fpgen data with zstandard", e)
        return True
    return False
