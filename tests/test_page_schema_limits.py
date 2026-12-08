import pytest
from pydantic import ValidationError

from src.api.schemas import page


@pytest.mark.parametrize(
    ("model", "field", "extra"),
    [
        (page.NavigateRequest, "url", {}),
        (page.ClickRequest, "selector", {}),
        (page.TypeRequest, "selector", {"text": "a"}),
        (page.HoverRequest, "selector", {}),
        (page.SelectRequest, "selector", {"values": ["a"]}),
        (page.DragRequest, "source", {"target": "b"}),
        (page.DragRequest, "target", {"source": "a"}),
        (page.FormField, "selector", {"value": "a"}),
        (page.DownloadRequest, "url", {}),
        (page.TabNewRequest, "url", {}),
    ],
)
def test_long_strings_are_refused(model, field, extra):
    model(**{field: "x" * 100, **extra})
    with pytest.raises(ValidationError):
        model(**{field: "x" * 10_000, **extra})
