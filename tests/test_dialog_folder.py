import pathlib
import sys

import pytest

from src.ui.bridge import core


def test_downloads_when_present(tmp_path, monkeypatch):
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    assert core._start_folder() == str(tmp_path)
    (tmp_path / "Downloads").mkdir()
    assert core._start_folder() == str(tmp_path / "Downloads")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="xdg-user-dirs is Linux only")
def test_localized_downloads(tmp_path, monkeypatch):
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    (tmp_path / "Загрузки").mkdir()
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config" / "user-dirs.dirs").write_text(
        'XDG_DOWNLOAD_DIR="$HOME/Загрузки"\n', encoding="utf-8"
    )
    assert core._start_folder() == str(tmp_path / "Загрузки")
