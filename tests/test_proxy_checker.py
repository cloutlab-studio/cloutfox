import time

from src.utils import proxy_checker


def test_one_answer_is_enough(monkeypatch):
    def ask(url, proxies, timeout):
        assert proxies["https"].startswith("socks5h://")
        if "ipinfo" not in url:
            raise ConnectionError("blocked")
        return "203.0.113.7"

    monkeypatch.setattr(proxy_checker, "_ask", ask)
    ok, message = proxy_checker.check_proxy_sync("socks5://user:p%40ss@198.51.100.2:1080")
    assert ok
    assert "203.0.113.7" in message


def test_all_failing_is_dead(monkeypatch):
    def ask(url, proxies, timeout):
        raise ConnectionError("Connection refused")

    monkeypatch.setattr(proxy_checker, "_ask", ask)
    ok, message = proxy_checker.check_proxy_sync("198.51.100.2:8080:user:pass")
    assert not ok
    assert "Connection refused" in message
    assert "user:pass" not in message


def test_gives_up_at_the_deadline(monkeypatch):
    def ask(url, proxies, timeout):
        time.sleep(3)
        return "203.0.113.7"

    monkeypatch.setattr(proxy_checker, "_ask", ask)
    started = time.monotonic()
    ok, _ = proxy_checker.check_proxy_sync("http://198.51.100.2:8080", timeout=1)
    assert not ok
    assert time.monotonic() - started < 2.9


def test_invalid_format():
    ok, _ = proxy_checker.check_proxy_sync("not a proxy")
    assert not ok


def test_reads_each_service():
    assert (
        proxy_checker._ip_from("https://api.ipify.org?format=json", '{"ip":"203.0.113.1"}')
        == "203.0.113.1"
    )
    trace = "fl=1\nip=203.0.113.2\nloc=DE\n"
    assert (
        proxy_checker._ip_from("https://www.cloudflare.com/cdn-cgi/trace", trace) == "203.0.113.2"
    )
    assert proxy_checker._ip_from("https://checkip.amazonaws.com", "203.0.113.3\n") == "203.0.113.3"
