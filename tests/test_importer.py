"""Profiles from other anti-detect browsers' exports."""

import base64
import io
import json
import threading
import zipfile

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.core.container import Container
from src.services.profile import importer

COOKIES = json.dumps(
    [{"domain": ".shop.example", "name": "sid", "value": "v", "path": "/", "expirationDate": 2e9}]
)


def _csv(rows: list[list[str]], delimiter: str = ",") -> bytes:
    out = io.StringIO()
    import csv

    csv.writer(out, delimiter=delimiter).writerows(rows)
    return out.getvalue().encode()


def _xlsx(rows: list[list[str]]) -> bytes:
    shared: list[str] = []

    def cell(col: int, row: int, value: str) -> str:
        ref = f"{chr(65 + col)}{row}"
        if value.isdigit():
            return f'<c r="{ref}"><v>{value}</v></c>'
        shared.append(value)
        return f'<c r="{ref}" t="s"><v>{len(shared) - 1}</v></c>'

    body = "".join(
        f'<row r="{r + 1}">' + "".join(cell(c, r + 1, v) for c, v in enumerate(row) if v) + "</row>"
        for r, row in enumerate(rows)
    )
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel_ns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    strings = "".join(
        f"<si><t>{s.replace('&', '&amp;').replace('<', '&lt;')}</t></si>" for s in shared
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook {ns} {rel_ns}><sheets><sheet name="A" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>{strings}</sst>")
        z.writestr(
            "xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{body}</sheetData></worksheet>"
        )
    return buf.getvalue()


ADSPOWER = [
    [
        "acc_id",
        "name",
        "group",
        "platform",
        "username",
        "password",
        "cookie",
        "proxytype",
        "proxy",
        "ua",
    ],
    [
        "1",
        "shop/01",
        "Shops",
        "facebook.com",
        "me",
        "pw",
        COOKIES,
        "socks5",
        "203.0.113.10:1080:user:pass",
        "Mozilla",
    ],
    ["2", "shop-02", "Shops", "", "", "", "", "http", "203.0.113.11:8080", ""],
    ["3", "shop-03", "", "", "", "", "", "ssh", "203.0.113.12:22", ""],
    ["4", "shop-04", "", "", "", "", "", "noproxy", "", ""],
]


def _check_adspower(found: importer.Plan) -> None:
    assert [r["name"] for r in found.rows] == ["shop_01", "shop-02", "shop-03", "shop-04"]
    first = found.rows[0]
    assert first["proxy"] == "socks5://user:pass@203.0.113.10:1080"
    assert first["folder"] == "Shops" and first["cookies"] == COOKIES
    assert first["os_type"] is None
    assert found.rows[1]["proxy"] == "http://203.0.113.11:8080"
    assert found.rows[2]["proxy"] == "" and found.rows[3]["proxy"] == ""
    assert any("ssh" in p for p in found.problems)
    assert found.used["name"] == "name" and found.used["cookies"] == "cookie"
    assert found.used["folder"] == "group"
    assert {"acc_id", "username", "password", "ua"} <= set(found.ignored)
    assert found.with_cookies == 1


def test_adspower_csv():
    _check_adspower(importer.load("export.csv", _csv(ADSPOWER)))


def test_adspower_semicolon_text():
    _check_adspower(importer.load("export.txt", _csv(ADSPOWER, ";")))


def test_adspower_xlsx():
    _check_adspower(importer.load("export.xlsx", _xlsx(ADSPOWER)))


def test_cp1251_csv_with_russian_headers():
    data = "Имя;Прокси;Теги;Заметка\nакк-1;198.51.100.7:3128;fb, us;первый\n".encode("cp1251")
    found = importer.load("list.csv", data)
    assert found.rows[0]["name"] == "акк-1"
    assert found.rows[0]["proxy"] == "198.51.100.7:3128"
    assert found.rows[0]["tags"] == ["fb", "us"] and found.rows[0]["notes"] == "первый"


def test_dolphin_like_json():
    data = {
        "data": [
            {
                "name": "fb-1",
                "platform": "windows",
                "tags": ["fb", {"name": "us"}],
                "notes": {"content": "warm"},
                "proxy": {
                    "type": "socks5",
                    "host": "203.0.113.20",
                    "port": 1080,
                    "login": "u",
                    "password": "p@ss",
                },
                "cookies": json.loads(COOKIES),
                "useragent": {"mode": "manual", "value": "Mozilla"},
            },
            {"name": "fb-2", "platform": "macos", "proxy": None},
        ]
    }
    found = importer.load("dolphin.json", json.dumps(data).encode())
    one, two = found.rows
    assert one["proxy"] == "socks5://u:p%40ss@203.0.113.20:1080"
    assert one["tags"] == ["fb", "us"] and one["notes"] == "warm" and one["cookies"]
    assert one["os_type"] == "windows" and two["os_type"] == "macos"
    assert two["proxy"] == ""
    assert "useragent" in found.ignored


def test_rows_without_names_duplicates_and_bad_cookies():
    rows = [["profile", "cookies", "tabs"], ["", "", "https://a.example https://b.example"]]
    rows += [["dup", "not cookies", ""], ["DUP", "", ""]]
    found = importer.load("x.csv", _csv(rows))
    assert [r["name"] for r in found.rows] == ["import-001", "dup"]
    assert found.rows[0]["start_urls"] == ["https://a.example", "https://b.example"]
    assert found.rows[1]["cookies"] == ""
    assert len(found.problems) == 2


@pytest.mark.parametrize(
    ("filename", "data"), [("x.xlsx", b"PK\x03\x04broken"), ("x.json", b'{"a": ')]
)
def test_unreadable_files(filename, data):
    with pytest.raises(importer.ProfileImportError):
        importer.load(filename, data)


def test_json_without_objects_has_no_profiles():
    assert importer.load("x.json", b"[1, 2]").rows == []


def test_xlsx_with_entities_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/workbook.xml", '<!DOCTYPE x [<!ENTITY a "aaaa">]><workbook/>')
    with pytest.raises(importer.ProfileImportError):
        importer.load("x.xlsx", buf.getvalue())


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    container = Container()
    imported = []
    done = threading.Event()

    def fake_import(name, os_type, text, engine="camoufox", profile_dir=None):
        imported.append((name, os_type, json.loads(text)[0]["name"]))
        done.set()
        return 1

    monkeypatch.setattr(importer, "import_cookies", fake_import)
    yield TestClient(create_app(container), base_url="http://127.0.0.1"), container, imported, done


def test_api_import_file_dry_run_and_create(client):
    http, container, imported, done = client
    body = {
        "filename": "export.csv",
        "content_base64": base64.b64encode(_csv(ADSPOWER)).decode(),
        "os_type": "linux",
        "dry_run": True,
    }
    r = http.post("/api/v1/profiles/import-file", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["planned"] == ["shop_01", "shop-02", "shop-03", "shop-04"]
    assert container.profile_manager.profiles == {}

    r = http.post("/api/v1/profiles/import-file", json={**body, "dry_run": False})
    out = r.json()
    assert out["created"] == ["shop_01", "shop-02", "shop-03", "shop-04"]
    assert out["cookies_pending"] == 1
    profile = container.profile_manager.profiles["shop_01"]
    assert profile.folder == "Shops" and profile.os_type == "linux"
    assert done.wait(5)
    assert imported == [("shop_01", "linux", "sid")]

    again = http.post("/api/v1/profiles/import-file", json={**body, "dry_run": False}).json()
    assert again["created"] == [] and len(again["skipped"]) == 4

    bad = {**body, "content_base64": "%%%"}
    assert http.post("/api/v1/profiles/import-file", json=bad).status_code == 400
    bad = {**body, "content_base64": base64.b64encode(b'{"a":').decode(), "filename": "x.json"}
    assert http.post("/api/v1/profiles/import-file", json=bad).status_code == 400


def test_panel_preview_then_create(client, tmp_path, monkeypatch):
    from src.ui.bridge import Bridge

    http, container, imported, done = client
    path = tmp_path / "export.xlsx"
    path.write_bytes(_xlsx(ADSPOWER))
    bridge = Bridge(container, lambda: None)
    assert bridge.bulk_create({"mode": "file"})["error"]
    monkeypatch.setattr(bridge, "_pick_open", lambda *a, **k: [str(path)])
    preview = bridge.import_file_pick()
    assert preview["count"] == 4 and preview["cookies"] == 1
    assert preview["sample"][0]["proxy"] == "socks5://203.0.113.10:1080"
    assert "user:pass" not in json.dumps(preview)
    result = bridge.bulk_create({"mode": "file", "os_type": "macos", "engine": "camoufox"})
    assert result["created"] == 4, result
    assert container.profile_manager.profiles["shop-02"].os_type == "macos"
    assert done.wait(5)
    assert bridge.bulk_create({"mode": "file"})["error"]


def test_a_cookie_file_is_not_a_profile_list():
    with pytest.raises(importer.ProfileImportError):
        importer.load("cookies.json", COOKIES.encode())
