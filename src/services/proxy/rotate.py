"""Mobile proxies' "change IP" links: an HTTP GET that makes the modem reconnect."""

from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request

from ...core.logging import get_logger

logger = get_logger("proxy.rotate")

TIMEOUT = 20


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirects are not followed", headers, fp)


def _public_host(host: str, port: int) -> None:
    """Refuse loopback, private and link-local targets: the rotate link is a URL
    from a profile, and the app must not become an SSRF gateway to this machine."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError) as e:
        raise ValueError(f"cannot resolve {host}") from e
    if not infos:
        raise ValueError(f"cannot resolve {host}")
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise ValueError(f"{host} resolves to a private or local address")


def rotate_ip(url: str, timeout: float = TIMEOUT) -> tuple[bool, str]:
    """Call the rotate link directly (not through the proxy). Returns (ok, short reply).

    The link carries the provider's key, so it is never logged. Only public
    http(s) hosts are called: a profile could otherwise point the app at this
    machine or the local network, and redirects are not followed.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False, "the rotate link must be an http(s) URL"
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        return False, "the rotate link has an invalid port"
    try:
        _public_host(parts.hostname, port)
    except ValueError as e:
        return False, str(e)
    request = urllib.request.Request(url, headers={"User-Agent": "CloutFox"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(300).decode("utf-8", "replace")
            return True, " ".join(body.split())[:160]
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        logger.info("IP rotation failed: %s", reason)
        return False, str(reason)[:160]
