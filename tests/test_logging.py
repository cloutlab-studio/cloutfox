import os

from src.core.logging import _prune_logs


def test_prune_logs_keeps_the_newest(tmp_path):
    for day in range(20):
        path = tmp_path / f"cloutfox_2024{day:02d}.log"
        path.write_text("x")
        os.utime(path, (day, day))
    _prune_logs(str(tmp_path), keep=3)
    names = sorted(path.name for path in tmp_path.glob("cloutfox_*.log"))
    assert names == [
        "cloutfox_202417.log",
        "cloutfox_202418.log",
        "cloutfox_202419.log",
    ]
