"""Archives picked in a file dialog cannot unpack past their limits or fill the disk."""

import json
import shutil
import sys
import zipfile
from collections import namedtuple

import pytest

from src.services import backup
from src.services.browser import extensions
from src.services.profile import transfer
from src.utils import archive
from src.utils.archive import ArchiveTooLarge, check_size

ZEROS = b"\0" * (4 * 1024 * 1024)


def _zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def test_check_size_counts_declared_sizes(tmp_path):
    with zipfile.ZipFile(_zip(tmp_path / "a.zip", {"a": ZEROS, "b": b"x"})) as zf:
        assert check_size(zf, tmp_path, 10 * 1024 * 1024, 10) == len(ZEROS) + 1
        with pytest.raises(ArchiveTooLarge, match="more than 1 MB"):
            check_size(zf, tmp_path, 1024 * 1024, 10)
        with pytest.raises(ArchiveTooLarge, match="2 files"):
            check_size(zf, tmp_path, 10 * 1024 * 1024, 1)


def test_check_size_keeps_free_space(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage(0, 0, archive.RESERVE_BYTES + 1024))
    with (
        zipfile.ZipFile(_zip(tmp_path / "a.zip", {"a": ZEROS})) as zf,
        pytest.raises(ArchiveTooLarge, match="free"),
    ):
        check_size(zf, tmp_path / "not" / "yet", 10 * 1024 * 1024, 10)


def test_profile_import_refuses_a_bomb_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(transfer, "MAX_IMPORT_BYTES", 1024 * 1024)
    path = _zip(
        tmp_path / "p.zip",
        {"profile.json": json.dumps({"name": "bomb"}), "data/big.bin": ZEROS},
    )
    ok, message = transfer.import_from_zip(str(path), str(tmp_path / "data"))
    assert not ok and "too large" in message
    assert not (tmp_path / "data" / "bomb").exists()


def test_profile_import_still_works(tmp_path):
    path = _zip(
        tmp_path / "p.zip",
        {"profile.json": json.dumps({"name": "fine"}), "data/prefs.js": b"user_pref();"},
    )
    ok, profile = transfer.import_from_zip(str(path), str(tmp_path / "data"))
    assert ok and profile.name == "fine"
    assert (tmp_path / "data" / "fine" / "prefs.js").read_bytes() == b"user_pref();"


def test_extension_install_refuses_a_bomb(tmp_path, monkeypatch):
    monkeypatch.setattr(extensions, "root", lambda: tmp_path / "ext")
    monkeypatch.setattr(extensions, "MAX_EXTENSION_BYTES", 1024 * 1024)
    path = _zip(tmp_path / "x.xpi", {"manifest.json": b"{}", "big.bin": ZEROS})
    with pytest.raises(extensions.ExtensionError, match="more than 1 MB"):
        extensions.install(str(path))
    assert list((tmp_path / "ext").iterdir()) == []


def test_backup_restore_refuses_a_bomb(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "MAX_RESTORE_FILES", 1)
    path = _zip(tmp_path / "b.zip", {"profiles.json": b"{}", "data/x": b"1"})
    with pytest.raises(backup.BackupError, match="2 files"):
        backup.restore(str(path), str(tmp_path / "out"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows ACLs")
def test_windows_work_root_is_not_readable_by_other_accounts():
    import subprocess

    from src.services.security.profile_data import work_root

    acl = subprocess.run(
        ["icacls", str(work_root())], capture_output=True, text=True, check=True
    ).stdout
    for group in ("Everyone", "BUILTIN\\Users", "NT AUTHORITY\\Authenticated Users"):
        assert group not in acl, acl
