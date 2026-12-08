"""`python -m camoufox fetch` with progress the app can read.

camoufox draws its download bar with rich, which shows nothing on a pipe, so the
app had no way to tell how far a 1.3 GB download had got. This script runs the
same command with that bar replaced by `PROGRESS <done> <total>` lines, one per
whole percent. It is started by path, so its own folder (app modules with names
like `session` and `cookies`) is dropped from sys.path before anything is imported.
"""

import sys

del sys.path[0]


def main() -> int:
    from camoufox import geolocation, pkgman
    from camoufox.__main__ import cli

    original = pkgman.webdl

    def webdl(url, desc=None, buffer=None, bar=True, progress_callback=None):
        if progress_callback is None:
            shown = [-1]

            def progress_callback(done: int, total: int) -> None:
                step = done * 100 // total if total else done >> 23
                if step != shown[0]:
                    shown[0] = step
                    print(f"PROGRESS {done} {total}", flush=True)

        return original(
            url, desc=desc, buffer=buffer, bar=False, progress_callback=progress_callback
        )

    pkgman.webdl = webdl
    geolocation.webdl = webdl
    try:
        cli(["fetch"], standalone_mode=False)
    except SystemExit as e:
        return int(e.code or 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
