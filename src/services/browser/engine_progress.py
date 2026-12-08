"""How far the browser downloads have got, for the panel's progress bar.

Camoufox (about 1.3 GB) and the Chrome engine download in the background on
first use; the panel shows one bar per engine while a download runs.
"""

from __future__ import annotations

import threading

_lock = threading.Lock()
_state: dict[str, tuple[int, int]] = {}


def report(engine: str, done: int, total: int) -> None:
    with _lock:
        _state[engine] = (max(0, done), max(0, total))


def clear(engine: str) -> None:
    with _lock:
        _state.pop(engine, None)


def snapshot() -> list[dict[str, int | str]]:
    """[{engine, done, total, percent}], percent -1 while the size is unknown."""
    with _lock:
        items = sorted(_state.items())
    return [
        {
            "engine": engine,
            "done": done,
            "total": total,
            "percent": min(100, done * 100 // total) if total else -1,
        }
        for engine, (done, total) in items
    ]


def signature() -> tuple:
    """Changes whenever a bar would move by a whole percent."""
    return tuple((s["engine"], s["percent"]) for s in snapshot())
