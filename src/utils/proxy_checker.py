"""Check Proxy: does the proxy carry traffic, and which IP does it exit from?

The check asks several IP services through the proxy at once and takes the first
answer, so a single slow or blocked service does not make a working proxy look
dead. Requests go through requests with PySocks, which speaks HTTP, HTTPS, SOCKS4
and SOCKS5 proxies with logins; host names are resolved by the proxy, as the
browser does.
"""

from __future__ import annotations

import asyncio
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from time import monotonic

from ..core.strings import get_string
from .proxy_parser import parse_proxy

_SERVICES = (
    "https://api.ipify.org?format=json",
    "https://www.cloudflare.com/cdn-cgi/trace",
    "https://ipinfo.io/json",
    "https://checkip.amazonaws.com",
)


def _ip_from(url: str, text: str) -> str | None:
    text = text.strip()
    if "cdn-cgi/trace" in url:
        fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        return fields.get("ip")
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            return None
        return data.get("ip") or data.get("origin")
    return text.splitlines()[0] if text else None


def _ask(url: str, proxies: dict[str, str], timeout: float) -> str:
    import requests

    resp = requests.get(url, proxies=proxies, timeout=(timeout, timeout))
    resp.raise_for_status()
    ip = _ip_from(url, resp.text)
    if not ip:
        raise ValueError(f"no IP in the answer from {url}")
    return ip


def check_proxy_sync(proxy_str: str, timeout: int = 10) -> tuple[bool, str]:
    from ..services.proxy.geo_check import _short_error, requests_proxy_url

    if not parse_proxy(proxy_str):
        return False, get_string("validation_invalid_proxy")
    try:
        url = requests_proxy_url(proxy_str)
    except Exception as e:
        return False, get_string("proxy_check_failed", error=_short_error(e))
    proxies = {"http": url, "https": url}
    deadline = monotonic() + timeout * 2
    errors: list[str] = []
    pool = ThreadPoolExecutor(max_workers=len(_SERVICES))
    try:
        pending = {pool.submit(_ask, service, proxies, timeout) for service in _SERVICES}
        while pending:
            left = deadline - monotonic()
            if left <= 0:
                break
            done, pending = wait(pending, timeout=left, return_when=FIRST_COMPLETED)
            for future in done:
                try:
                    ip = future.result()
                except Exception as e:
                    errors.append(_short_error(e))
                else:
                    return True, get_string("proxy_check_success", ip=ip)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    reason = errors[0] if errors else get_string("proxy_check_timeout")
    return False, get_string("proxy_check_failed", error=reason)


async def check_proxy(proxy_str: str, timeout: int = 10) -> tuple[bool, str]:
    return await asyncio.to_thread(check_proxy_sync, proxy_str, timeout)
