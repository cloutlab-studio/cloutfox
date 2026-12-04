import socket

from src.services.proxy import rotate


def test_rotate_refuses_private_hosts_and_bad_urls(monkeypatch):
    monkeypatch.setattr(
        rotate.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))],
    )
    ok, message = rotate.rotate_ip("http://example.com/rotate")
    assert ok is False
    assert "private" in message
    assert rotate.rotate_ip("file:///etc/passwd")[0] is False
    assert rotate.rotate_ip("http://example.com:abc/")[0] is False
    assert rotate.rotate_ip("not a url")[0] is False


def test_rotate_calls_a_public_host_without_redirects(monkeypatch):
    monkeypatch.setattr(
        rotate.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))
        ],
    )

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size):
            return b"rotated"

    class Opener:
        def open(self, request, timeout):
            return Response()

    monkeypatch.setattr(rotate.urllib.request, "build_opener", lambda *handlers: Opener())
    ok, reply = rotate.rotate_ip("http://example.com/rotate")
    assert ok is True
    assert reply == "rotated"
