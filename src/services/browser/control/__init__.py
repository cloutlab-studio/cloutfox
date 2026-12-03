"""Remote control of a running profile's pages.

runner.py starts `serve()` next to the browser. It listens on 127.0.0.1 on a
random port, requires a random per-launch token, and announces itself on
stdout as "CONTROL:<port>:<token>" so the launcher can forward API calls.
`POST /shutdown` with the same token asks the runner to close the browser the
way a signal does; the launcher uses it where there are no signals (Windows).
"""

from .common import (
    ALLOWED_SCHEMES,
    MAX_TEXT,
    TOKEN_HEADER,
    ControlError,
    _check_files,
    _check_url,
    _target,
)
from .controller import PageController
from .files import _name_from, _reserve, _safe_name, download_dir_for
from .server import build_app, serve
from .storage import _origin

__all__ = [
    "ALLOWED_SCHEMES",
    "MAX_TEXT",
    "TOKEN_HEADER",
    "ControlError",
    "PageController",
    "_check_files",
    "_check_url",
    "_name_from",
    "_origin",
    "_reserve",
    "_safe_name",
    "_target",
    "build_app",
    "download_dir_for",
    "serve",
]
