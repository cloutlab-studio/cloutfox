import builtins
import sys

import pytest

from src.services.browser import zstd_fallback

zstandard = pytest.importorskip("zstandard")


@pytest.fixture
def packed(tmp_path):
    data = bytes(range(256)) * 4096
    path = tmp_path / "values.dat.zst"
    path.write_bytes(zstandard.ZstdCompressor().compress(data))
    return path, data


def test_reads_forward_and_back(packed):
    path, data = packed
    f = zstd_fallback.IndexedZstdFile(str(path))
    f.seek(1000)
    assert f.read(10) == data[1000:1010]
    f.seek(500_000)
    assert f.read(5) == data[500_000:500_005]
    f.seek(3)
    assert f.read(4) == data[3:7]
    assert f.tell() == 7
    f.close()


def test_installs_when_the_native_module_is_blocked(monkeypatch):
    monkeypatch.delitem(sys.modules, "indexed_zstd", raising=False)
    real_import = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name == "indexed_zstd":
            raise ImportError("DLL load failed while importing indexed_zstd")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    assert zstd_fallback.install() is True
    assert sys.modules["indexed_zstd"].IndexedZstdFile is zstd_fallback.IndexedZstdFile
    monkeypatch.delitem(sys.modules, "indexed_zstd")


def test_keeps_a_module_that_loads(monkeypatch):
    stub = type(sys)("indexed_zstd")
    monkeypatch.setitem(sys.modules, "indexed_zstd", stub)
    assert zstd_fallback.install() is False
    assert sys.modules["indexed_zstd"] is stub
