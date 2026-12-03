"""Limits for unpacking ZIP archives a person picked in a file dialog.

zipfile stops each member at its declared size, so the sum of declared sizes
is what an archive can write. A small archive can still declare terabytes
(a zip bomb): refuse it before anything is written, by count, by size and by
the free space where it would land.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import zipfile

# Kept free on the disk after unpacking, so the system and the browsers keep working.
RESERVE_BYTES = 1024 * 1024 * 1024


class ArchiveTooLarge(ValueError):
    pass


def _existing(path: pathlib.Path) -> pathlib.Path:
    path = path.resolve()
    while not path.exists() and path.parent != path:
        path = path.parent
    return path


def check_size(
    archive: zipfile.ZipFile,
    target: str | os.PathLike,
    max_bytes: int,
    max_files: int,
    members: list[zipfile.ZipInfo] | None = None,
) -> int:
    """Total unpacked size of `members` (default: all); raises ArchiveTooLarge."""
    infos = archive.infolist() if members is None else members
    if len(infos) > max_files:
        raise ArchiveTooLarge(f"the archive has {len(infos)} files, more than {max_files}")
    total = sum(info.file_size for info in infos)
    if total > max_bytes:
        raise ArchiveTooLarge(
            f"the archive unpacks to {total // 1024 // 1024} MB, "
            f"more than {max_bytes // 1024 // 1024} MB"
        )
    free = shutil.disk_usage(_existing(pathlib.Path(target))).free
    if total > free - RESERVE_BYTES:
        raise ArchiveTooLarge(
            f"the archive unpacks to {total // 1024 // 1024} MB and the disk has "
            f"{max(free, 0) // 1024 // 1024} MB free"
        )
    return total
