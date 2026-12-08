import asyncio
import contextlib
import os
import signal
import sys

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
)

from camoufox.async_api import AsyncCamoufox

from src.core.config import HEADLESS, RESTORE_TABS
from src.services.browser import camoufox_fetch, control, launch_opts, session, start_page, warmup
from src.services.browser.fingerprint import load_or_create
from src.services.proxy.geo_check import requests_proxy_url
from src.utils.proxy_parser import parse_proxy

_shutdown = asyncio.Event()

# How often the open tabs are snapshotted. The browser is stopped by killing
# this process, so whatever was saved last is what the next launch reopens.
TAB_SNAPSHOT_SECONDS = 2.0


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _safe_print(message: str) -> None:
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        fallback = (message + "\n").encode("utf-8", errors="replace")
        sys.stdout.buffer.write(fallback)
        sys.stdout.flush()


def _compact_error(exc: Exception, limit: int = 700) -> str:
    text = " ".join(str(exc).split())
    if "Call log:" in text:
        text = text.split("Call log:", 1)[0].strip()
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def _setup_signals(loop: asyncio.AbstractEventLoop) -> None:
    try:
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, _shutdown.set)
    except NotImplementedError:
        pass


def _open_urls(context: object) -> list[str]:
    return [p.url for p in context.pages if not p.is_closed()]


async def restore_tabs(context: object, urls: list[str]) -> int:
    """Reopen saved tabs: the first in the existing blank tab, the rest in new ones.

    Waits only for navigation to commit, so a slow site does not hold up the
    launch; a tab that fails to load stays open on whatever it reached.
    """
    if not urls:
        return 0
    first = context.pages[0] if context.pages else await context.new_page()
    pages = [first] + [await context.new_page() for _ in urls[1:]]
    for page in pages:
        start_page.mark(page)

    async def go(page: object, url: str) -> None:
        try:
            await page.goto(url, wait_until="commit", timeout=15_000)
        except Exception as e:
            _safe_print(f"Could not restore tab {url}: {_compact_error(e, 120)}")

    await asyncio.gather(*(go(p, u) for p, u in zip(pages, urls, strict=True)))
    await pages[0].bring_to_front()
    return len(urls)


async def open_first_tabs(context: object, profile_dir: str, start_urls: list[str]) -> int:
    """Reopen last session's tabs; without any, open the profile's start URLs.

    Returns how many tabs were opened, so the runner knows whether the browser
    still needs the search page."""
    restored = await restore_tabs(context, session.load(profile_dir)) if RESTORE_TABS else 0
    if restored:
        _safe_print(f"Restored {restored} tab(s)")
        return restored
    if start_urls:
        opened = await restore_tabs(context, start_urls)
        _safe_print(f"Opened {len(start_urls)} start page(s)")
        return opened
    return 0


async def snapshot_tabs(context: object, profile_dir: str, stop: asyncio.Event) -> None:
    """Save the open tabs whenever they change, until `stop` is set."""
    last: list[str] = []
    while not stop.is_set():
        # asyncio.TimeoutError, not the builtin: they only became one in 3.11.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=TAB_SNAPSHOT_SECONDS)
        if stop.is_set():
            # The last tab closing ends the session; keep the previous snapshot
            # instead of saving the now-empty window.
            return
        urls = session.restorable(_open_urls(context))
        if urls and urls != last and session.save(profile_dir, urls):
            last = urls


def geo_overrides(timezone: str, locale: str) -> dict:
    """Launch options that pin the timezone / locale instead of following the IP.

    Camoufox's geoip only fills in the timezone and locale when they are unset
    (setdefault for the config key, and `locale=` is applied after geoip), so the
    pinned values win while geolocation and the WebRTC IP still follow the proxy.
    """
    options: dict = {}
    if timezone:
        options["config"] = {"timezone": timezone}
    if locale:
        options["locale"] = locale
    return options


def exit_ip(proxy_str: str) -> str:
    """The exit IP Camoufox's geoip should use, looked up with DNS through the proxy.

    With `geoip=True` Camoufox looks it up itself, and for a socks5:// or
    socks4:// proxy that resolves the lookup hosts with the machine's own
    resolver at every launch.
    """
    from camoufox.ip import public_ip

    try:
        return public_ip(requests_proxy_url(proxy_str))
    except Exception as e:
        # The raw error is a urllib3 retry chain (class names, object addresses,
        # the lookup host); log it, but report something a user can act on.
        if not proxy_str or proxy_str == "None":
            raise
        _safe_print(f"Exit IP lookup failed: {_compact_error(e, 300)}")
        parsed = parse_proxy(proxy_str)
        server = parsed["server"].split("://", 1)[-1] if parsed else "the proxy"
        raise ProxyUnreachable(f"no internet connection through proxy {server}") from e


class ProxyUnreachable(RuntimeError):
    pass


def _real_proxy(proxy_str: str) -> str | None:
    return proxy_str if proxy_str and proxy_str != "None" else None


def needs_bridge(proxy_config: dict | None) -> bool:
    """Proxies Camoufox cannot log in to itself.

    Playwright-Firefox refuses a SOCKS5 proxy with a password at launch ("Browser
    does not support socks5 proxy authentication"), and does not answer the 407
    of a WireGuard tunnel's wireproxy (an HTTP proxy with a login on loopback).
    """
    if not proxy_config or not proxy_config.get("username"):
        return False
    server = proxy_config["server"]
    return server.startswith(("socks5://", "socks5h://")) or server.startswith("http://127.0.0.1:")


async def start_bridge(proxy_str: str):
    """A loopback HTTP proxy without a password that logs in to the real proxy.

    It runs in this process, so it ends with the browser, and on Linux it serves
    only this OS user. Target names go to the proxy unresolved.
    """
    from chrome_engine.proxy_bridge import ProxyBridge, Upstream

    bridge = await ProxyBridge(Upstream.parse(proxy_str)).start()
    _safe_print(f"Proxy with a password goes through local bridge {bridge.url}")
    return bridge


async def run_browser(
    profile_name: str,
    proxy_str: str,
    os_type: str,
    timezone: str = "",
    locale: str = "",
) -> int:
    profile_dir = launch_opts.profile_dir(profile_name)
    opts = launch_opts.load()
    proxy_str = launch_opts.proxy(proxy_str, opts)
    warmup_urls = warmup.urls_from(opts)
    # A warm-up's tabs are not the person's session: neither restored nor saved.
    keep_tabs = RESTORE_TABS and not warmup_urls
    sp = (
        start_page.from_options(opts.get("start_page"), profile_name, _safe_print)
        if not warmup_urls and not HEADLESS
        else None
    )

    launch_config = {
        "headless": HEADLESS,
        "os": os_type,
        "fingerprint": load_or_create(profile_dir, os_type),
        "humanize": True,
        "block_images": False,
        "user_data_dir": profile_dir,
        "persistent_context": True,
        **geo_overrides(timezone, locale),
    }
    if opts.get("extensions"):
        launch_config["addons"] = opts["extensions"]

    proxy_config = parse_proxy(proxy_str)
    if proxy_config:
        launch_config["proxy"] = proxy_config

    _safe_print(f"Starting browser for {profile_name}...")

    bridge = None
    try:
        # The installers ship without the browser: the first launch may wait for it.
        await asyncio.to_thread(camoufox_fetch.ensure, _safe_print)
        # Blocking (up to ~30 s over a slow proxy), so off the event loop; inside
        # the try so a dead proxy reports LAUNCH_FAILED like any launch error.
        await asyncio.to_thread(
            launch_opts.rotate_before_launch, opts.get("proxy_rotate_url"), _safe_print
        )
        if opts.get("internal_tunnel"):
            launch_opts.check_internal_tunnel(
                timezone, locale, bool(opts.get("geo_guard")), _safe_print
            )
            # Without an exit IP nothing can make WebRTC show the right address.
            launch_config["block_webrtc"] = True
            _safe_print(launch_opts.geo_line(None, None))
        else:
            if opts.get("geo_guard"):
                await asyncio.to_thread(
                    launch_opts.geo_guard, _real_proxy(proxy_str), timezone, locale, _safe_print
                )
            ip = await asyncio.to_thread(exit_ip, proxy_str)
            launch_config["geoip"] = ip
            country = await asyncio.to_thread(launch_opts.country_of, ip)
            _safe_print(launch_opts.geo_line(ip, country))
        if needs_bridge(proxy_config):
            bridge = await start_bridge(proxy_str)
            launch_config["proxy"] = {"server": bridge.url}
        async with AsyncCamoufox(**launch_config) as context:
            if not context.pages:
                await context.new_page()
            opened = 0
            if not warmup_urls:
                opened = await open_first_tabs(context, profile_dir, opts.get("start_urls") or [])

            close_event = asyncio.Event()

            def on_page_close(_page: object) -> None:
                # The session ends when the last tab closes, not the first one.
                if not [p for p in context.pages if not p.is_closed()]:
                    close_event.set()

            def watch(page: object) -> None:
                page.on("close", on_page_close)

            for page in context.pages:
                watch(page)
            context.on("page", watch)
            context.on("close", lambda: close_event.set())

            control_runner, port, token = await control.serve(
                context, _shutdown.set, control.download_dir_for(profile_name), start_page=sp
            )
            if sp is not None:
                if not opened:
                    try:
                        await sp.open_first(context, port)
                    except Exception as e:
                        _safe_print(f"Start page: {type(e).__name__}: {_compact_error(e, 200)}")
                sp.watch(context, port)
            # CONTROL must precede BROWSER_STARTED: the launcher reports the
            # profile ready on BROWSER_STARTED and callers may control it at once.
            _safe_print(f"CONTROL:{port}:{token}")
            _safe_print("BROWSER_STARTED")

            snapshot_task = (
                asyncio.create_task(snapshot_tabs(context, profile_dir, close_event))
                if keep_tabs
                else None
            )
            warmup_task = (
                asyncio.create_task(
                    warmup.run_and_close(context, warmup_urls, _safe_print, close_event)
                )
                if warmup_urls
                else None
            )
            close_task = asyncio.create_task(close_event.wait())
            shutdown_task = asyncio.create_task(_shutdown.wait())

            done, pending = await asyncio.wait(
                [close_task, shutdown_task],
                return_when=asyncio.FIRST_COMPLETED,
            )

            if close_task in done:
                _safe_print("BROWSER_CLOSED")
            elif keep_tabs:
                # Graceful shutdown (signal): the tabs are still open, save them.
                session.save(profile_dir, _open_urls(context))
            if snapshot_task:
                snapshot_task.cancel()
            if warmup_task:
                warmup_task.cancel()
                await asyncio.gather(warmup_task, return_exceptions=True)
            await control_runner.cleanup()

            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

            return 0

    except asyncio.CancelledError:
        _safe_print("LAUNCH_CANCELLED")
        return 1
    except Exception as e:
        _safe_print(f"LAUNCH_FAILED: {type(e).__name__}: {_compact_error(e, 220)}")
        return 1
    finally:
        if bridge is not None:
            await bridge.stop()


async def _async_main() -> int:
    loop = asyncio.get_running_loop()
    _setup_signals(loop)
    return await run_browser(*sys.argv[1:6])


if __name__ == "__main__":
    _configure_stdio()

    if len(sys.argv) < 4:
        _safe_print("Usage: python runner.py <name> <proxy> <os> [timezone] [locale]")
        sys.exit(1)

    exit_code = 1
    try:
        exit_code = asyncio.run(_async_main())
    except KeyboardInterrupt:
        _safe_print("Interrupted by user")
        exit_code = 130

    sys.exit(exit_code)
