"""Snapshot refs, downloads, console and network of a page controller."""

import asyncio
import os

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


def _camoufox_fetched() -> bool:
    try:
        from camoufox.pkgman import installed_verstr

        return bool(installed_verstr())
    except Exception:
        return False


_INDEX = """<html><head><title>Kit</title></head><body>
<button onclick="document.title='pressed'">Press me</button>
<a href="/file.csv">Get file</a>
<iframe src="/frame"></iframe>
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
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def _scenario(context, base: str, downloads: str, page_console: bool = True) -> None:
    if not context.pages:
        await context.new_page()
    c = PageController(context, downloads)
    await c.dispatch("navigate", {"url": base + "/"})
    await c.dispatch("pause", {"ms": 500})

    snap = (await c.dispatch("snapshot", {}))["snapshot"]
    press = next(line for line in snap.splitlines() if "Press me" in line)
    inner = next(line for line in snap.splitlines() if "Inner" in line)
    press_ref = press.split("[ref=")[1].split("]")[0]
    inner_ref = inner.split("[ref=")[1].split("]")[0]
    assert inner_ref.startswith("f")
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
