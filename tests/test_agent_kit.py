"""Snapshot refs, downloads, console and network of a page controller."""

import asyncio
import os
import re
import time

import pytest

from src.services.browser.control import (
    ControlError,
    PageController,
    _name_from,
    _reserve,
    _safe_name,
    _target,
)


@pytest.mark.parametrize(
    ("selector", "expected"),
    [
        ("e12", "aria-ref=e12"),
        ("f1e3", "aria-ref=f1e3"),
        ("ref=e7", "aria-ref=e7"),
        (" aria-ref=e2 ", "aria-ref=e2"),
        ("#e12", "#e12"),
        ("text=e12", "text=e12"),
        ("role=button[name='Go']", "role=button[name='Go']"),
    ],
)
def test_refs_become_aria_ref_selectors(selector, expected):
    assert _target(selector) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("../../.bashrc", "bashrc"),
        ("C:\\Windows\\evil.exe", "evil.exe"),
        ('a<b>:c"?.txt', "a_b__c__.txt"),
        ("", "download"),
        ("...", "download"),
    ],
)
def test_download_names_stay_inside_the_folder(name, expected):
    assert _safe_name(name) == expected


def test_reserve_never_reuses_a_name(tmp_path):
    first = _reserve(str(tmp_path / "p"), "log.txt")
    second = _reserve(str(tmp_path / "p"), "log.txt")
    assert os.path.basename(first) == "log.txt"
    assert os.path.basename(second) == "log (1).txt"


def test_name_from_url_and_content_type():
    assert _name_from("https://a.test/x/report%20one.csv?sig=1", "text/csv") == "report one.csv"
    assert _name_from("https://a.test/logs/123", "text/plain; charset=utf-8") == "123.txt"
    assert _name_from("https://a.test/", "application/json") == "download.json"


class _Context:
    pages: list = []


def test_download_needs_exactly_one_target():
    controller = PageController(_Context())
    with pytest.raises(ControlError, match="either"):
        asyncio.run(controller.download())
    with pytest.raises(ControlError, match="either"):
        asyncio.run(controller.download(url="https://a.test/", selector="e1"))


def test_wait_for_needs_something_to_wait_for():
    with pytest.raises(ControlError, match="selector"):
        asyncio.run(PageController(_Context()).wait_for())


def test_fill_form_checks_every_field_first():
    controller = PageController(_Context())
    with pytest.raises(ControlError, match="at least one"):
        asyncio.run(controller.fill_form([]))


class _Request:
    method = "POST"
    resource_type = "fetch"
    frame = None


class _Response:
    request = _Request()

    def __init__(self, url, status=200):
        self.url = url
        self.status = status


def test_wait_response_sees_a_reply_that_came_after_the_last_action():
    async def main():
        c = PageController(_Context())
        c._acted_at = 0.0
        c._on_response(_Response("https://a.test/api/login?x=1", 302))
        return await c._wait_response("/api/login", 1_000)

    got = asyncio.run(main())
    assert got["status"] == 302 and "_page" not in got


def test_wait_response_ignores_replies_older_than_the_last_action():
    async def main():
        c = PageController(_Context())
        c._on_response(_Response("https://a.test/api/save"))
        c._acted_at = time.time() + 1
        waiting = asyncio.ensure_future(c._wait_response("/api/save", 2_000))
        await asyncio.sleep(0.05)
        assert not waiting.done()
        c._on_response(_Response("https://a.test/api/other"))
        c._on_response(_Response("https://a.test/api/save", 201))
        got = await waiting
        assert c._response_waiters == []
        return got

    assert asyncio.run(main())["status"] == 201


def test_wait_response_times_out_with_a_plain_message():
    async def main():
        c = PageController(_Context())
        await c._wait_response("/never", 100)

    with pytest.raises(ControlError, match="No response"):
        asyncio.run(main())


def test_acting_actions_move_the_response_mark():
    c = PageController(_Context())
    with pytest.raises(ControlError):
        asyncio.run(c.dispatch("fill_form", {"fields": []}))
    assert c._acted_at > 0
    mark = c._acted_at
    with pytest.raises(ControlError):
        asyncio.run(c.dispatch("wait_for", {}))
    assert c._acted_at == mark


def test_screenshot_takes_full_page_or_a_selector():
    with pytest.raises(ControlError, match="either"):
        asyncio.run(_Shot().screenshot(full_page=True, selector="e1"))


class _Shot(PageController):
    def __init__(self):
        super().__init__(_Context())

    async def _page(self):
        return object()


def _ref_of(snapshot: str, text: str) -> str:
    line = next(line for line in snapshot.splitlines() if text in line)
    return re.search(r"[\[(]((?:f\d+)?e\d+)[\])]", line.split(text, 1)[1]).group(1)


def _camoufox_fetched() -> bool:
    try:
        from camoufox.pkgman import installed_verstr

        return bool(installed_verstr())
    except Exception:
        return False


_INDEX = """<html><head><title>Kit</title></head><body>
<button onclick="document.title='pressed'">Press me</button>
<button onclick="document.getElementById('out').innerHTML='<p>Revealed text</p><button>Next step</button>'">Reveal</button>
<div id="out"></div>
<a href="/file.csv">Get file</a>
<iframe src="/frame"></iframe>
<form><input name="email"><textarea name="note"></textarea>
<input type="checkbox" name="agree"><select name="plan">
<option value="free">Free plan</option><option value="pro">Pro plan</option></select>
<button type="button" id="save" onclick="fetch('/api/save').then(() => history.pushState({}, '', '/done'))">Save</button></form>
<script>
console.log('hello'); console.error('bad thing');
fetch('/api/missing');
setTimeout(() => { throw new Error('boom') }, 10);
</script></body></html>"""


def _chrome_exe():
    try:
        from chrome_engine.fetch import installed_executable

        return installed_executable()
    except Exception:
        return None


async def _index(request):
    from aiohttp import web

    return web.Response(text=_INDEX, content_type="text/html")


async def _frame(request):
    from aiohttp import web

    return web.Response(
        text="<button onclick=\"parent.document.title='inner'\">Inner</button>",
        content_type="text/html",
    )


async def _file_csv(request):
    from aiohttp import web

    return web.Response(
        text="a,b\n1,2\n",
        content_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=report.csv"},
    )


async def _log(request):
    from aiohttp import web

    return web.Response(text="step 1 ok\nstep 2 failed\n", content_type="text/plain")


async def _site():
    from aiohttp import web

    app = web.Application()
    app.router.add_get("/", _index)
    app.router.add_get("/frame", _frame)
    app.router.add_get("/file.csv", _file_csv)
    app.router.add_get("/logs/42", _log)
    app.router.add_get("/api/save", _log)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def _scenario(context, base: str, downloads: str, page_console: bool = True) -> None:
    if not context.pages:
        await context.new_page()
    c = PageController(context, downloads)
    opened = await c.dispatch("navigate", {"url": base + "/", "changes": True})
    assert opened["title"] == "Kit" and 'button "Press me"' in opened["snapshot"]
    await c.dispatch("pause", {"ms": 500})

    full = (await c.dispatch("snapshot", {"mode": "full"}))["snapshot"]
    assert '- button "Press me" [ref=' in full and "/url: /file.csv" in full
    snap = (await c.dispatch("snapshot", {}))["snapshot"]
    assert len(snap) < len(full) and "/file.csv" not in snap
    press_ref = _ref_of(snap, "Press me")
    inner_ref = _ref_of(snap, "Inner")
    assert inner_ref.startswith("f") and f"[Get file]({_ref_of(snap, 'Get file')})" in snap
    assert press_ref in full and inner_ref in full

    controls = (await c.dispatch("snapshot", {"mode": "interactive"}))["snapshot"]
    assert f'button "Press me" [{press_ref}]' in controls
    found = (await c.dispatch("snapshot", {"find": "press"}))["snapshot"]
    assert "Press me" in found and "Reveal" not in found
    form_only = (await c.dispatch("snapshot", {"selector": "form"}))["snapshot"]
    assert "Save" in form_only and "Press me" not in form_only
    first = await c.dispatch("snapshot", {"max_chars": 40})
    assert first["truncated"] and first["next_offset"] > 0
    rest = await c.dispatch("snapshot", {"offset": first["next_offset"]})
    assert rest["snapshot"] and not rest["snapshot"].startswith(first["snapshot"])

    revealed = await c.dispatch("click", {"selector": _ref_of(snap, "Reveal"), "changes": True})
    assert "snapshot" not in revealed and revealed["added"] >= 2
    added = [line for line in revealed["changes"].splitlines() if line.startswith("+ ")]
    assert any("Revealed text" in line for line in added)
    assert any('button "Next step"' in line for line in added)
    again = await c.dispatch("snapshot", {"changes": True})
    assert again["changes"] == "" and again["added"] == again["removed"] == 0

    assert (await c.dispatch("click", {"selector": press_ref}))["title"] == "pressed"
    assert (await c.dispatch("click", {"selector": inner_ref}))["title"] == "inner"

    got = await c.dispatch("download", {"selector": "text=Get file"})
    assert got["state"] == "done" and got["name"] == "report.csv"
    assert got["text"] == "a,b\n1,2\n"
    inline = await c.dispatch("download", {"url": base + "/logs/42"})
    assert inline["name"] == "42.txt" and "step 2 failed" in inline["text"]
    attached = await c.dispatch("download", {"url": base + "/file.csv"})
    assert attached["name"] == "report (1).csv"
    assert sorted(os.listdir(downloads)) == ["42.txt", "report (1).csv", "report.csv"]
    listed = (await c.dispatch("downloads", {}))["downloads"]
    assert [d["name"] for d in listed] == ["report.csv", "42.txt", "report (1).csv"]
    assert len((await c.dispatch("tabs", {}))["tabs"]) == 1

    messages = (await c.dispatch("console", {}))["messages"]
    errors = (await c.dispatch("console", {"errors_only": True}))["messages"]
    if page_console:
        assert {"hello", "bad thing"} <= {m["text"] for m in messages}
        assert {m["type"] for m in errors} == {"error", "pageerror"}
        assert any("boom" in m["text"] for m in errors)
    else:
        # The Chrome engine hides page console calls from DevTools (sites probe
        # for that); only the browser's own messages, like a failed load, arrive.
        assert any("404" in m["text"] for m in errors)

    failed = (await c.dispatch("network", {"failed_only": True}))["requests"]
    assert [r["status"] for r in failed if r["url"].endswith("/api/missing")] == [404]
    frames = (await c.dispatch("network", {"match": "/frame"}))["requests"]
    assert frames[0]["type"] == "document"
    background = (await c.dispatch("network", {"match": "/logs/42"}))["requests"]
    assert background == []
    background = await c.dispatch("network", {"match": "/logs/42", "tab": "all"})
    assert background["requests"][0]["status"] == 200
    await c.dispatch("network", {"clear": True})
    assert (await c.dispatch("network", {}))["requests"] == []

    await c.dispatch("wait_for", {"load_state": "networkidle"})
    await c.dispatch("wait_for", {"selector": press_ref, "state": "visible"})

    form = await c.dispatch(
        "fill_form",
        {
            "fields": [
                {"selector": "input[name=email]", "value": "user@example.com"},
                {"selector": "textarea[name=note]", "value": "two\nlines"},
                {"selector": "input[name=agree]", "value": "true"},
                {"selector": "select[name=plan]", "value": "Pro plan"},
            ]
        },
    )
    assert [f["kind"] for f in form["filled"]] == ["fill", "fill", "check", "select"]
    values = await c.dispatch(
        "evaluate",
        {
            "script": "[document.querySelector('[name=email]').value,"
            " document.querySelector('[name=note]').value,"
            " document.querySelector('[name=agree]').checked,"
            " document.querySelector('[name=plan]').value]"
        },
    )
    assert values["result"] == ["user@example.com", "two\nlines", True, "pro"]
    with pytest.raises(ControlError, match="Field 2"):
        await c.dispatch(
            "fill_form",
            {
                "fields": [
                    {"selector": "input[name=email]", "value": "x"},
                    {"selector": "#missing", "value": "y"},
                ],
                "timeout": 500,
            },
        )

    await c.dispatch("click", {"selector": "#save"})
    await c.dispatch("pause", {"ms": 300})
    saved = await c.dispatch("wait_for", {"response": "/api/save", "url": "/done"})
    assert saved["response"]["status"] == 200 and saved["url"].endswith("/done")
    shot = await c.dispatch("screenshot", {"selector": "#save"})
    assert shot["png_base64"]

    # A plain navigation since the last snapshot: the diff is still against this page.
    await c.dispatch("navigate", {"url": base + "/frame"})
    await c.dispatch("snapshot", {})
    await c.dispatch("navigate", {"url": base + "/"})
    await c.dispatch("pause", {"ms": 300})
    after_plain_navigation = await c.dispatch("click", {"selector": "text=Reveal", "changes": True})
    assert "snapshot" not in after_plain_navigation and after_plain_navigation["added"] >= 2

    added = await c.dispatch("add_cookies", {"cookies": [{"name": "k", "value": "v", "url": base}]})
    assert added["imported"] == 1
    assert "k" in {x["name"] for x in (await c.dispatch("cookies", {}))["cookies"]}
    changed = await c.dispatch("set_storage", {"items": {"lang": "de"}})
    assert changed["origin"] == base and changed["keys"] >= 1
    stored = (await c.dispatch("storage", {"origin": base}))["origins"]
    assert stored == [{"origin": base, "local_storage": {"lang": "de"}}]
    assert "challenge" not in await c.dispatch("snapshot", {"mode": "interactive"})
    await c.dispatch("evaluate", {"script": "document.title = 'Just a moment...'"})
    assert (await c.dispatch("snapshot", {"mode": "interactive"}))["challenge"] == "cloudflare"


@pytest.mark.skipif(not _camoufox_fetched(), reason="Camoufox not fetched")
def test_real_camoufox_refs_downloads_console_network(tmp_path):
    from camoufox.async_api import AsyncCamoufox

    async def main() -> None:
        runner, base = await _site()
        try:
            async with AsyncCamoufox(
                headless=True, persistent_context=True, user_data_dir=str(tmp_path / "profile")
            ) as context:
                await _scenario(context, base, str(tmp_path / "downloads"))
        finally:
            await runner.cleanup()

    asyncio.run(asyncio.wait_for(main(), 150))


@pytest.mark.skipif(_chrome_exe() is None, reason="Chrome engine not fetched")
def test_real_chrome_engine_refs_downloads_console_network(tmp_path):
    from chrome_engine.engine import ChromeEngine

    async def main() -> None:
        runner, base = await _site()
        engine = ChromeEngine(
            tmp_path / "profile", executable=_chrome_exe(), headless=True, geoip=False
        )
        try:
            context = await engine.start()
            await _scenario(context, base, str(tmp_path / "downloads"), page_console=False)
        finally:
            await engine.stop()
            await runner.cleanup()

    asyncio.run(asyncio.wait_for(main(), 150))
