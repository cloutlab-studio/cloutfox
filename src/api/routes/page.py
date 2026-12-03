"""Control the pages of a running profile: navigate, read, click, type, capture."""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ...services.browser.launcher import BrowserControlError
from ..dependencies import get_browser_launcher, get_profile_manager
from ..helpers import require_profile
from ..schemas.page import (
    ClickAtRequest,
    ClickRequest,
    DialogsRequest,
    DownloadRequest,
    DragRequest,
    EvaluateRequest,
    FillFormRequest,
    HoverRequest,
    KeyboardTypeRequest,
    NavigateRequest,
    PauseRequest,
    PressRequest,
    ScrollRequest,
    SelectRequest,
    StorageRequest,
    TabNewRequest,
    TypeRequest,
    UploadRequest,
    WaitRequest,
)

if TYPE_CHECKING:
    from ...interfaces import IBrowserLauncher, IProfileManager

router = APIRouter(prefix="/browser/{name}/page", tags=["page"])


def _run(
    name: str,
    pm: IProfileManager,
    bl: IBrowserLauncher,
    action: str,
    params: dict[str, Any] | None = None,
    timeout: float = 60,
) -> Any:
    require_profile(name, pm)
    try:
        return bl.control(name, action, params or {}, timeout=timeout)
    except BrowserControlError as e:
        raise HTTPException(status_code=e.status, detail=str(e)) from e


_PM = Depends(get_profile_manager)
_BL = Depends(get_browser_launcher)


@router.post("/navigate")
def navigate(name: str, body: NavigateRequest, pm=_PM, bl=_BL) -> dict:
    """Open a URL (http, https or about:) in the active tab."""
    return _run(name, pm, bl, "navigate", body.model_dump())


@router.post("/back")
def back(name: str, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "back")


@router.post("/forward")
def forward(name: str, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "forward")


@router.post("/reload")
def reload(name: str, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "reload")


@router.get("/snapshot")
def snapshot(
    name: str,
    max_chars: int = Query(40_000, ge=500, le=200_000),
    refs: bool = Query(True, description="Mark elements with refs and include iframes"),
    mode: Literal["compact", "interactive", "full"] = Query(
        "compact",
        description="compact: no layout wrappers or URLs; interactive: only what can be "
        "clicked or typed into, under its headings; full: Playwright's tree as is",
    ),
    selector: str | None = Query(None, max_length=2_000, description="Only this element"),
    find: str | None = Query(None, max_length=500, description="Only lines with this text"),
    offset: int = Query(0, ge=0, description="First line, from next_offset of a long result"),
    changes: bool = Query(False, description="Only what differs from the previous snapshot"),
    pm=_PM,
    bl=_BL,
) -> dict:
    """Accessibility tree of the active tab; its refs work in place of selectors."""
    params = {
        "max_chars": max_chars,
        "refs": refs,
        "mode": mode,
        "selector": selector,
        "find": find,
        "offset": offset,
        "changes": changes,
    }
    return _run(name, pm, bl, "snapshot", params)


@router.get("/text")
def text(
    name: str,
    selector: str = "body",
    max_chars: int = Query(40_000, ge=500, le=200_000),
    pm=_PM,
    bl=_BL,
) -> dict:
    return _run(name, pm, bl, "text", {"selector": selector, "max_chars": max_chars})


@router.post("/click")
def click(name: str, body: ClickRequest, pm=_PM, bl=_BL) -> dict:
    """Click the first element matching a Playwright selector (CSS, text=, role=)."""
    return _run(name, pm, bl, "click", body.model_dump())


@router.post("/type")
def type_text(name: str, body: TypeRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "type", body.model_dump())


@router.post("/press")
def press(name: str, body: PressRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "press", body.model_dump())


@router.post("/click-at")
def click_at(name: str, body: ClickAtRequest, pm=_PM, bl=_BL) -> dict:
    """Click viewport coordinates (as on a non-full-page screenshot)."""
    return _run(name, pm, bl, "click_at", body.model_dump())


@router.post("/keyboard")
def keyboard_type(name: str, body: KeyboardTypeRequest, pm=_PM, bl=_BL) -> dict:
    """Type text into the focused element."""
    return _run(name, pm, bl, "keyboard_type", body.model_dump())


@router.post("/hover")
def hover(name: str, body: HoverRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "hover", body.model_dump())


@router.post("/scroll")
def scroll(name: str, body: ScrollRequest, pm=_PM, bl=_BL) -> dict:
    """Mouse-wheel scroll over the viewport, or scroll an element into view."""
    return _run(name, pm, bl, "scroll", body.model_dump())


@router.post("/select")
def select(name: str, body: SelectRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "select", body.model_dump())


@router.post("/drag")
def drag(name: str, body: DragRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "drag", body.model_dump())


@router.post("/upload")
def upload(name: str, body: UploadRequest, pm=_PM, bl=_BL) -> dict:
    """Attach local files from CLOUTFOX_UPLOAD_DIRS to a file input or file picker."""
    return _run(name, pm, bl, "upload", body.model_dump(), timeout=140)


@router.post("/pause")
def pause(name: str, body: PauseRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "pause", body.model_dump(), timeout=90)


@router.post("/dialogs")
def dialogs(name: str, body: DialogsRequest, pm=_PM, bl=_BL) -> dict:
    """Recent JS dialogs; accept=true/false changes how the next ones are answered."""
    return _run(name, pm, bl, "dialogs", body.model_dump())


@router.post("/wait")
def wait_for(name: str, body: WaitRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "wait_for", body.model_dump())


@router.post("/fill-form")
def fill_form(name: str, body: FillFormRequest, pm=_PM, bl=_BL) -> dict:
    """Fill several inputs, checkboxes and selects in one call."""
    return _run(name, pm, bl, "fill_form", body.model_dump())


@router.post("/download")
def download(name: str, body: DownloadRequest, pm=_PM, bl=_BL) -> dict:
    """Save a file through the browser: click a selector, or open a URL in a background tab.
    Files go to CLOUTFOX_DOWNLOAD_DIR/<profile>; text files come back as text too."""
    return _run(name, pm, bl, "download", body.model_dump(), timeout=body.timeout / 1000 + 30)


@router.get("/downloads")
def downloads(
    name: str,
    limit: int = Query(20, ge=1, le=50),
    clear: bool = False,
    pm=_PM,
    bl=_BL,
) -> dict:
    """Files the browser downloaded since it started, the person's included."""
    return _run(name, pm, bl, "downloads", {"limit": limit, "clear": clear})


@router.get("/console")
def console(
    name: str,
    errors_only: bool = False,
    tab: str = Query("active", pattern="^(active|all)$"),
    limit: int = Query(100, ge=1, le=300),
    clear: bool = False,
    pm=_PM,
    bl=_BL,
) -> dict:
    """Console messages and uncaught errors of the active tab (or all tabs)."""
    params = {"errors_only": errors_only, "tab": tab, "limit": limit, "clear": clear}
    return _run(name, pm, bl, "console", params)


@router.get("/network")
def network(
    name: str,
    match: str | None = Query(None, max_length=500),
    failed_only: bool = False,
    include_assets: bool = False,
    tab: str = Query("active", pattern="^(active|all)$"),
    limit: int = Query(100, ge=1, le=500),
    clear: bool = False,
    pm=_PM,
    bl=_BL,
) -> dict:
    """Requests of the active tab (or all tabs): method, URL, status, resource type."""
    params = {
        "match": match,
        "failed_only": failed_only,
        "include_assets": include_assets,
        "tab": tab,
        "limit": limit,
        "clear": clear,
    }
    return _run(name, pm, bl, "network", params)


@router.get("/screenshot", responses={200: {"content": {"image/png": {}}}})
def screenshot(
    name: str,
    full_page: bool = False,
    selector: str | None = Query(None, max_length=2_000),
    format: str = Query("png", pattern="^(png|json)$"),
    pm=_PM,
    bl=_BL,
) -> Any:
    """PNG of the active tab, or of one element with `selector`; `format=json` returns it
    base64-encoded with url and title."""
    params: dict[str, Any] = {"full_page": full_page}
    if selector:
        params["selector"] = selector
    result = _run(name, pm, bl, "screenshot", params)
    if format == "json":
        return result
    return Response(
        base64.b64decode(result["png_base64"]),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@router.get("/storage")
def storage(
    name: str,
    origin: str | None = Query(None, max_length=2_000),
    pm=_PM,
    bl=_BL,
) -> dict:
    """localStorage of the sites open in tabs, per origin; `origin` keeps one."""
    return _run(name, pm, bl, "storage", {"origin": origin})


@router.post("/storage")
def set_storage(name: str, body: StorageRequest, pm=_PM, bl=_BL) -> dict:
    """Change the active tab's localStorage: clear, remove keys, set items."""
    return _run(name, pm, bl, "set_storage", body.model_dump())


@router.post("/evaluate")
def evaluate(name: str, body: EvaluateRequest, pm=_PM, bl=_BL) -> dict:
    """Run JavaScript in the active tab and return its JSON-serialisable result."""
    return _run(name, pm, bl, "evaluate", body.model_dump())


@router.get("/tabs")
def tabs(name: str, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "tabs")


@router.post("/tabs")
def tab_new(name: str, body: TabNewRequest, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "tab_new", body.model_dump())


@router.post("/tabs/{index}/select")
def tab_select(name: str, index: int, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "tab_select", {"index": index})


@router.delete("/tabs/{index}")
def tab_close(name: str, index: int, pm=_PM, bl=_BL) -> dict:
    return _run(name, pm, bl, "tab_close", {"index": index})
