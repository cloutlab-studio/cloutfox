from typing import Literal

from pydantic import BaseModel, Field


class Watched(BaseModel):
    changes: bool = Field(
        False,
        description="Return what the action changed on the page (compact snapshot lines with "
        "+ and -), or the whole compact snapshot when it opened another page",
    )


class NavigateRequest(Watched):
    url: str = Field(max_length=8_000)
    wait_until: Literal["load", "domcontentloaded", "networkidle", "commit"] = "load"


class ClickRequest(Watched):
    selector: str = Field(
        max_length=2_000,
        description="A ref from the snapshot (e12) or a Playwright selector: CSS, text=..., "
        "role=button[name='...']",
    )
    timeout: int = Field(10_000, ge=100, le=120_000)


class TypeRequest(Watched):
    selector: str = Field(max_length=2_000)
    text: str = Field(max_length=20_000)
    submit: bool = Field(False, description="Press Enter after typing")
    clear: bool = Field(True, description="Replace the field's value instead of appending")
    timeout: int = Field(10_000, ge=100, le=120_000)
    delay: float = Field(0, ge=0, le=300, description="Milliseconds between key presses")


class PressRequest(Watched):
    key: str = Field(max_length=100, description="Key name such as Enter, Tab, Escape, Control+A")
    selector: str | None = Field(None, max_length=2_000)


class ClickAtRequest(Watched):
    x: float = Field(ge=0, description="Viewport X in CSS pixels, as on a screenshot")
    y: float = Field(ge=0, description="Viewport Y in CSS pixels, as on a screenshot")


class KeyboardTypeRequest(Watched):
    text: str = Field(max_length=20_000)
    delay: float = Field(0, ge=0, le=300, description="Milliseconds between key presses")


class HoverRequest(Watched):
    selector: str = Field(max_length=2_000)
    timeout: int = Field(10_000, ge=100, le=120_000)


class ScrollRequest(Watched):
    dy: float = Field(600, ge=-20_000, le=20_000, description="Pixels down (negative: up)")
    dx: float = Field(0, ge=-20_000, le=20_000, description="Pixels right (negative: left)")
    selector: str | None = Field(
        None, max_length=2_000, description="Scroll this element into view instead"
    )
    timeout: int = Field(10_000, ge=100, le=120_000)


class SelectRequest(Watched):
    selector: str = Field(max_length=2_000)
    values: list[str] = Field(min_length=1, max_length=50, description="Option values or labels")
    timeout: int = Field(10_000, ge=100, le=120_000)


class DragRequest(Watched):
    source: str = Field(max_length=2_000)
    target: str = Field(max_length=2_000)
    timeout: int = Field(10_000, ge=100, le=120_000)


class UploadRequest(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=20, description="Local file paths")
    selector: str = Field(
        "input[type=file]",
        max_length=2_000,
        description="A file input, or a button that opens the file picker",
    )
    timeout: int = Field(15_000, ge=100, le=120_000)


class PauseRequest(BaseModel):
    ms: int = Field(ge=1, le=60_000)


class DialogsRequest(BaseModel):
    accept: bool | None = Field(None, description="Accept (true) or dismiss (false) future dialogs")
    prompt_text: str | None = Field(None, max_length=2_000)


class WaitRequest(BaseModel):
    selector: str | None = Field(
        None, max_length=2_000, description="Selector or snapshot ref to wait for"
    )
    state: Literal["attached", "detached", "visible", "hidden"] = "visible"
    load_state: Literal["load", "domcontentloaded", "networkidle"] | None = None
    url: str | None = Field(
        None, max_length=2_000, description="Wait until the tab's URL contains this text"
    )
    response: str | None = Field(
        None,
        max_length=2_000,
        description="Wait for a response whose URL contains this text; one that arrived "
        "after the last action counts",
    )
    timeout: int = Field(15_000, ge=100, le=120_000)


class FormField(BaseModel):
    selector: str = Field(max_length=2_000, description="Snapshot ref (e12) or Playwright selector")
    value: str = Field(
        max_length=20_000,
        description="Text for inputs; true/false for checkboxes and radios; "
        "option value or label for selects",
    )


class FillFormRequest(Watched):
    fields: list[FormField] = Field(min_length=1, max_length=50)
    timeout: int = Field(10_000, ge=100, le=120_000)


class DownloadRequest(BaseModel):
    url: str | None = Field(
        None, max_length=8_000, description="Open this URL in a background tab and save it"
    )
    selector: str | None = Field(
        None, max_length=2_000, description="Click this element and save the download"
    )
    timeout: int = Field(60_000, ge=1_000, le=600_000)
    max_chars: int = Field(
        20_000, ge=0, le=200_000, description="Text of a text file to return; 0: none"
    )


class EvaluateRequest(BaseModel):
    script: str = Field(
        max_length=200_000,
        description="JavaScript expression or function body, e.g. document.title",
    )


class StorageRequest(BaseModel):
    items: dict[str, str] = Field(
        default_factory=dict, max_length=10_000, description="Keys to set to these values"
    )
    remove: list[str] = Field(default_factory=list, max_length=10_000, description="Keys to delete")
    clear: bool = Field(False, description="Empty the site's localStorage first")


class TabNewRequest(BaseModel):
    url: str | None = Field(None, max_length=8_000)
