"""Check what a running profile's browser presents against the profile and its exit IP.

The controller's `probe` action runs PROBE_JS in a background about:blank tab,
so no website sees the reads. `assess` turns the answer, the profile's OS and
engine and an optional geo check into a list of findings: ok, warn (a site may
notice) or fail (the fingerprint contradicts itself or the profile).
"""

from __future__ import annotations

import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ...core.strings import get_string

PROBE_JS = """() => {
    const out = {
        ua: navigator.userAgent,
        platform: navigator.platform,
        webdriver: navigator.webdriver === true,
        language: navigator.language,
        languages: Array.from(navigator.languages || []),
        cores: navigator.hardwareConcurrency,
        touch: navigator.maxTouchPoints,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        offset: new Date().getTimezoneOffset(),
        screen: [screen.width, screen.height, screen.availWidth, screen.availHeight],
        inner: [innerWidth, innerHeight],
        outer: [outerWidth, outerHeight],
        dpr: devicePixelRatio,
        webgl: null,
        fonts: {},
    };
    try {
        const gl = document.createElement("canvas").getContext("webgl");
        if (gl) {
            const info = gl.getExtension("WEBGL_debug_renderer_info");
            out.webgl = {
                vendor: gl.getParameter(info ? info.UNMASKED_VENDOR_WEBGL : gl.VENDOR),
                renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
            };
        }
    } catch (e) {}
    const ctx = document.createElement("canvas").getContext("2d");
    const sample = "mmmmmmmmmmlliWW@#0";
    const width = (font) => { ctx.font = "72px " + font; return ctx.measureText(sample).width; };
    const bases = ["monospace", "serif", "sans-serif"];
    const base = bases.map(width);
    for (const name of FONTS) {
        out.fonts[name] = bases.some((b, i) => width('"' + name + '", ' + b) !== base[i]);
    }
    return out;
}"""

# Fonts only one OS ships, as Camoufox's per-OS font sets have them.
SIGNATURE_FONTS = {
    "windows": ("Segoe UI", "Consolas"),
    "macos": ("Helvetica Neue", "Menlo"),
    "linux": ("Cantarell", "Ubuntu"),
}
OS_NAMES = {"windows": "Windows", "macos": "macOS", "linux": "Linux"}
_SOFTWARE_GL = ("swiftshader", "llvmpipe", "softpipe", "software", "basic render")
# Graphics APIs that give an OS away in the WebGL renderer string.
_GL_HINTS = {
    "windows": ("direct3d", "d3d11", "d3d9"),
    "macos": ("apple m", "apple gpu", "metal"),
    "linux": ("mesa", "llvmpipe"),
}


def script() -> str:
    fonts = [f for names in SIGNATURE_FONTS.values() for f in names]
    return PROBE_JS.replace("FONTS", repr(fonts).replace("'", '"'), 1)


def _ua_os(ua: str) -> str | None:
    if "Windows" in ua:
        return "windows"
    if "Macintosh" in ua or "Mac OS X" in ua:
        return "macos"
    if "Linux" in ua or "X11" in ua:
        return "linux"
    return None


def _platform_os(platform: str) -> str | None:
    p = (platform or "").lower()
    if p.startswith("win"):
        return "windows"
    if p.startswith("mac"):
        return "macos"
    if p.startswith("linux") or p.startswith("x11"):
        return "linux"
    return None


def _item(check: str, status: str, detail: str = "") -> dict[str, str]:
    return {
        "check": check,
        "title": get_string(f"fpcheck_{check}"),
        "status": status,
        "detail": detail,
    }


def _expected(expected: str, got: str) -> str:
    return get_string("fpcheck_expected", expected=expected, got=got)


def _same_zone(a: str, b: str) -> bool:
    if a == b:
        return True
    try:
        now = datetime.datetime.now(datetime.UTC)
        return now.astimezone(ZoneInfo(a)).utcoffset() == now.astimezone(ZoneInfo(b)).utcoffset()
    except (ZoneInfoNotFoundError, ValueError):
        return False


def _device(probe: dict[str, Any], os_type: str, engine: str) -> list[dict[str, str]]:
    items = []
    if probe.get("webdriver"):
        items.append(_item("webdriver", "fail", get_string("fpcheck_webdriver_on")))
    else:
        items.append(_item("webdriver", "ok"))

    ua = str(probe.get("ua") or "")
    want = OS_NAMES[os_type]
    got = _ua_os(ua)
    if got == os_type:
        items.append(_item("user_agent", "ok", ua))
    else:
        items.append(_item("user_agent", "fail", _expected(want, OS_NAMES.get(got or "", ua))))

    platform = str(probe.get("platform") or "")
    got = _platform_os(platform)
    status = "ok" if got == os_type else "fail"
    items.append(
        _item("platform", status, platform if got == os_type else _expected(want, platform))
    )

    firefox = "Firefox/" in ua and "Chrome/" not in ua
    chrome = "Chrome/" in ua
    if (engine == "chrome" and chrome) or (engine != "chrome" and firefox):
        items.append(_item("engine", "ok"))
    else:
        wanted = "Chrome" if engine == "chrome" else "Firefox"
        items.append(_item("engine", "fail", _expected(wanted, ua)))

    fonts = probe.get("fonts") or {}
    own = [f for f in SIGNATURE_FONTS[os_type] if fonts.get(f)]
    foreign = [
        f
        for other, names in SIGNATURE_FONTS.items()
        if other != os_type
        for f in names
        if fonts.get(f)
    ]
    if foreign:
        items.append(
            _item("fonts", "fail", get_string("fpcheck_fonts_foreign", fonts=", ".join(foreign)))
        )
    elif not own:
        names = ", ".join(SIGNATURE_FONTS[os_type])
        items.append(
            _item("fonts", "warn", get_string("fpcheck_fonts_missing", os=want, fonts=names))
        )
    else:
        items.append(_item("fonts", "ok", ", ".join(own)))

    gl = probe.get("webgl") or {}
    renderer = str(gl.get("renderer") or "")
    lowered = renderer.lower()
    if not renderer:
        items.append(_item("webgl", "warn", get_string("fpcheck_webgl_none")))
    elif any(s in lowered for s in _SOFTWARE_GL):
        items.append(
            _item("webgl", "warn", get_string("fpcheck_webgl_software", renderer=renderer))
        )
    elif any(
        hint in lowered for other, hints in _GL_HINTS.items() if other != os_type for hint in hints
    ):
        items.append(_item("webgl", "fail", _expected(want, renderer)))
    else:
        items.append(_item("webgl", "ok", renderer))

    screen = probe.get("screen") or [0, 0, 0, 0]
    inner = probe.get("inner") or [0, 0]
    size = f"{screen[0]}×{screen[1]}"
    if screen[0] < 800 or screen[1] < 600:
        items.append(_item("screen", "warn", get_string("fpcheck_screen_small", screen=size)))
    elif screen[2] > screen[0] or screen[3] > screen[1] or inner[0] > screen[0]:
        window = f"{inner[0]}×{inner[1]}"
        items.append(
            _item("screen", "warn", get_string("fpcheck_screen_window", window=window, screen=size))
        )
    else:
        items.append(_item("screen", "ok", f"{size}, ×{probe.get('dpr')}"))

    cores = probe.get("cores")
    if isinstance(cores, int) and 1 <= cores <= 128:
        items.append(_item("cores", "ok", str(cores)))
    else:
        items.append(_item("cores", "warn", str(cores)))
    return items


def _geo(probe: dict[str, Any], geo: Any) -> list[dict[str, str]]:
    if geo is None:
        return []
    if not geo.exit_ip:
        return [_item("exit_ip", "warn", get_string("fpcheck_no_geo", error=geo.error or ""))]
    items = []
    browser_tz = str(probe.get("timezone") or "")
    if geo.timezone:
        if _same_zone(browser_tz, geo.timezone):
            items.append(_item("timezone", "ok", browser_tz))
        else:
            items.append(_item("timezone", "fail", _expected(geo.timezone, browser_tz)))
    language = str(probe.get("language") or "")
    region = language.rsplit("-", 1)[-1].upper() if "-" in language else ""
    if geo.country and region and not region.isdigit() and region != geo.country:
        items.append(
            _item(
                "language",
                "warn",
                get_string("fpcheck_language_country", language=language, country=geo.country),
            )
        )
    elif language:
        items.append(_item("language", "ok", language))
    exit_status = "warn" if geo.warnings else "ok"
    detail = f"{geo.exit_ip} · {geo.country or '?'}"
    items.append(_item("exit_ip", exit_status, detail))
    for warning in geo.warnings:
        items.append(_item("exit_ip", "warn", warning.message))
    return items


def assess(probe: dict[str, Any], os_type: str, engine: str, geo: Any = None) -> dict[str, Any]:
    """Findings for a probe of the browser; `geo` is a GeoCheckResult or None."""
    if os_type not in OS_NAMES:
        os_type = "windows"
    items = _device(probe, os_type, engine) + _geo(probe, geo)
    worst = "ok"
    for item in items:
        if item["status"] == "fail":
            worst = "fail"
        elif item["status"] == "warn" and worst == "ok":
            worst = "warn"
    return {"status": worst, "items": items}


TEST_PAGES = {
    "creepjs": "https://abrahamjuliot.github.io/creepjs/",
    "browserleaks": "https://browserleaks.com/",
}


def _geo_for(bl: Any, profile: Any) -> Any:
    from ..proxy.geo_check import check_geo

    if not profile.wireguard:
        return check_geo(profile.proxy, profile.timezone, profile.locale)
    with bl.wireguard_proxy(profile.name) as proxy:
        return check_geo(proxy, profile.timezone, profile.locale)


def run(bl: Any, profile: Any, with_geo: bool = True) -> dict[str, Any]:
    """Probe a running profile's browser and assess it; the geo part goes out through
    the profile's proxy or tunnel to the Check IP services (a few seconds)."""
    found = bl.control(profile.name, "probe", {}, timeout=30, record=False)["probe"]
    geo = geo_error = None
    if with_geo:
        try:
            geo = _geo_for(bl, profile)
        except Exception as e:
            geo_error = str(e) or type(e).__name__
    result = assess(found, profile.os_type, profile.engine, geo)
    if geo_error:
        result["items"].append(
            _item("exit_ip", "warn", get_string("fpcheck_no_geo", error=geo_error))
        )
        if result["status"] == "ok":
            result["status"] = "warn"
    result["probe"] = found
    return result
