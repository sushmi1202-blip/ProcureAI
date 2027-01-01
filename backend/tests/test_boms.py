import asyncio
import io
import secrets
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.main import app
from app.models import Bom, BomImportPreview, BomItem, Membership, User, Workspace
from app.services.auth_service import hash_password
from app.services.bom_parser import MAX_FILE_BYTES, MAX_REQUEST_BYTES


ORIGIN = "http://127.0.0.1:5173"
BASE = "/api/v1/boms"
CSV = b"name,quantity,unit\nSteel bracket,12,pcs\nHex fastener,2.5,kg\n"


class BomClient:
    def __init__(self, role=None, password=None):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000", headers={"Origin": ORIGIN},
        )
        self.headers = {}
        if role:
            response = self.request("POST", "/api/v1/auth/login", json={
                "email": f"{role}@procureai.example", "password": password,
            })
            assert response.status_code == 200
            self.headers = {"X-CSRF-Token": response.json()["csrf_token"]}

    def request(self, method, path, **kwargs):
        kwargs.setdefault("headers", self.headers)
        return asyncio.run(self.client.request(method, path, **kwargs))

    def preview(self, workspace, data=CSV, filename="materials.csv", mime="text/csv"):
        return self.request("POST", f"{BASE}/preview", params={"workspace_id": workspace},
                            files={"file": (filename, data, mime)})

    def close(self):
        asyncio.run(self.client.aclose())


@pytest.fixture(scope="session")
def credentials():
    password = secrets.token_urlsafe(24)
    return password, hash_password(password)


@pytest.fixture
def bom_setup(test_engine, credentials):
    _, hashed = credentials
    with Session(test_engine) as db:
        first, second, private = Workspace(name="Demo A"), Workspace(name="Demo B"), Workspace(name="Private Demo")
        db.add_all([first, second, private])
        db.flush()
        for role in ("admin", "buyer", "viewer", "otherbuyer"):
            user = User(name=f"Demo {role}", email=f"{role}@procureai.example", password_hash=hashed)
            db.add(user)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=first.id, role="buyer" if role == "otherbuyer" else role))
            if role == "admin":
                db.add(Membership(user_id=user.id, workspace_id=second.id, role="admin"))
        db.commit()
        return first.id, second.id, private.id


@pytest.fixture
def clients(test_engine, credentials):
    def override_db():
        with Session(test_engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    opened = []

    def make(role=None):
        client = BomClient(role, credentials[0])
        opened.append(client)
        return client

    try:
        yield make
    finally:
        for client in opened:
            client.close()
        app.dependency_overrides.pop(get_db, None)


def workbook_bytes(rows):
    book = Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    output = io.BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def rewrite_zip(data, extra_name, extra_data, compression=zipfile.ZIP_DEFLATED):
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(output, "w", compression) as target:
        for entry in source.infolist():
            target.writestr(entry.filename, source.read(entry.filename))
        target.writestr(extra_name, extra_data)
    return output.getvalue()


def test_csv_preview_import_list_and_single_use(clients, bom_setup, test_engine):
    workspace, _, _ = bom_setup
    client = clients("buyer")
    preview = client.preview(workspace)
    assert preview.status_code == 200
    data = preview.json()
    assert data["valid"] and len(data["rows"]) == 2 and not data["errors"]
    assert data["rows"][1]["quantity"] == "2.5"
    with Session(test_engine) as db:
        assert db.scalar(select(func.count()).select_from(Bom)) == 0
    result = client.request("POST", f"{BASE}/import", params={"workspace_id": workspace}, json={
        "name": "Demo Assembly", "preview_token": data["preview_token"],
    })
    assert result.status_code == 201
    bom = result.json()
    assert bom["item_count"] == 2 and bom["filename"] == "materials.csv"
    assert client.request("GET", f"{BASE}/{bom['id']}", params={"workspace_id": workspace}).json() == bom
    replay = client.request("POST", f"{BASE}/import", params={"workspace_id": workspace}, json={
        "name": "Duplicate", "preview_token": data["preview_token"],
    })
    assert replay.status_code == 404
    page = client.request("GET", BASE, params={"workspace_id": workspace, "limit": 1}).json()
    assert page["total"] == 1 and page["items"][0]["id"] == bom["id"]
    with Session(test_engine) as db:
        assert db.scalar(select(BomItem).where(BomItem.name == "Hex fastener")).quantity == Decimal("2.5000")
        assert db.execute(text("PRAGMA foreign_key_check")).all() == []


def test_excel_preview_and_import(clients, bom_setup):
    workspace, _, _ = bom_setup
    client = clients("admin")
    data = workbook_bytes([["Material name", "Quantity", "Units"], ["Demo steel", 4, "pcs"], ["Demo resin", 1.25, None]])
    response = client.preview(workspace, data, "materials.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert response.status_code == 200
    preview = response.json()
    assert preview["valid"] and preview["rows"][1]["unit"] == "pcs"
    imported = client.request("POST", f"{BASE}/import", params={"workspace_id": workspace}, json={
        "name": "Excel Demo", "preview_token": preview["preview_token"],
    })
    assert imported.status_code == 201 and imported.json()["item_count"] == 2


@pytest.mark.parametrize("data,code", [
    (b"", 422),
    (b"name,unit\nSteel,pcs\n", 422),
    (b"name,quantity\n", 422),
    (b"name,name,quantity\nA,B,1\n", 422),
    (b"name,quantity\n\x00,1\n", 422),
    (b"name,quantity\n\"unclosed,1\n", 422),
    (b"PK\x03\x04not-csv", 415),
])
def test_invalid_csv_structure(clients, bom_setup, data, code):
    assert clients("buyer").preview(bom_setup[0], data).status_code == code


def test_row_level_errors_prevent_import(clients, bom_setup):
    client = clients("buyer")
    result = client.preview(bom_setup[0], b"name,quantity,unit\nGood,3,pcs\nZero,0,pcs\nNegative,-2,pcs\nBad,abc,pcs\n,1,pcs\nFormula,NaN,pcs\n")
    assert result.status_code == 200
    data = result.json()
    assert not data["valid"] and data["preview_token"] is None
    assert [r["row"] for r in data["rows"]] == [2]
    assert {(e["row"], e["field"]) for e in data["errors"]} == {
        (3, "quantity"), (4, "quantity"), (5, "quantity"), (6, "name"), (7, "quantity"),
    }


def test_formula_and_macro_files_are_rejected(clients, bom_setup):
    client = clients("buyer")
    workbook = workbook_bytes([["name", "quantity"], ["Demo part", "=1+1"]])
    result = client.preview(bom_setup[0], workbook, "demo.xlsx", "application/octet-stream")
    assert result.status_code == 200
    assert not result.json()["valid"] and "formulas" in result.json()["errors"][0]["message"]
    macro = rewrite_zip(workbook, "xl/vbaProject.bin", b"not-a-macro")
    assert client.preview(bom_setup[0], macro, "demo.xlsx", "application/octet-stream").status_code == 422
    assert client.preview(bom_setup[0], workbook, "demo.xlsm", "application/octet-stream").status_code == 415


def test_unsafe_archives_and_types(clients, bom_setup):
    client = clients("buyer")
    book = workbook_bytes([["name", "quantity"], ["Demo", 1]])
    for name, content in [
        ("../escape.xml", b"<x/>"),
        ("xl/evil.xml", b'<!DOCTYPE x [<!ENTITY y "z">]><x>&y;</x>'),
        ("xl/_rels/evil.rels", b'<Relationships><Relationship TargetMode="External" Target="https://example.test"/></Relationships>'),
    ]:
        unsafe = rewrite_zip(book, name, content)
        assert client.preview(bom_setup[0], unsafe, "demo.xlsx", "application/octet-stream").status_code == 422
    bomb = rewrite_zip(book, "xl/huge.xml", b"x" * (2 * 1024 * 1024))
    assert client.preview(bom_setup[0], bomb, "demo.xlsx", "application/octet-stream").status_code == 413
    assert client.preview(bom_setup[0], b"not a zip", "demo.xlsx", "application/octet-stream").status_code == 415
    assert client.preview(bom_setup[0], CSV, "demo.csv", "image/png").status_code == 415


def test_file_and_request_size_limits(clients, bom_setup):
    client = clients("buyer")
    assert client.preview(bom_setup[0], b"x" * (MAX_FILE_BYTES + 1)).status_code == 413
    assert client.request("POST", f"{BASE}/preview", params={"workspace_id": bom_setup[0]},
                          content=b"x" * (MAX_REQUEST_BYTES + 1),
                          headers={**client.headers, "Content-Type": "multipart/form-data; boundary=x"}).status_code == 413


def test_chunked_request_is_limited_without_content_length(clients, bom_setup):
    client = clients("buyer")

    async def chunks():
        yield b'--demo\r\nContent-Disposition: form-data; name="file"; filename="demo.csv"\r\nContent-Type: text/csv\r\n\r\n'
        for _ in range(90):
            yield b"x" * 65536
        yield b"\r\n--demo--\r\n"

    response = asyncio.run(client.client.post(
        f"{BASE}/preview", params={"workspace_id": bom_setup[0]}, content=chunks(),
        headers={**client.headers, "Content-Type": "multipart/form-data; boundary=demo"},
    ))
    assert response.status_code == 413


def test_malformed_multipart_is_rejected(clients, bom_setup):
    client = clients("buyer")
    body = (
        b'--demo\r\nContent-Disposition: form-data; name="file"; filename="demo.csv"\r\n'
        b'Content-Type: text/csv\r\n\r\nname,quantity\nDemo,1\n'
        b'\r\n--demo\r\nInvalid Header\r\n'
    )
    response = client.request("POST", f"{BASE}/preview", params={"workspace_id": bom_setup[0]},
                              content=body, headers={**client.headers, "Content-Type": "multipart/form-data; boundary=demo"})
    assert response.status_code == 400


def test_row_limit_and_error_cap(clients, bom_setup):
    client = clients("buyer")
    too_many = b"name,quantity\n" + b"Demo,1\n" * 2001
    assert client.preview(bom_setup[0], too_many).status_code == 413
    result = client.preview(bom_setup[0], b"name,quantity\n" + b"Demo,0\n" * 101).json()
    assert len(result["errors"]) == 100 and result["errors_truncated"] and not result["valid"]


def test_permissions_workspace_and_token_isolation(clients, bom_setup):
    first, second, private = bom_setup
    admin, buyer, viewer, otherbuyer, anon = [clients(role) for role in ("admin", "buyer", "viewer", "otherbuyer", None)]
    assert anon.preview(first).status_code == 401
    assert viewer.preview(first).status_code == 403
    assert viewer.request("GET", BASE, params={"workspace_id": first}).status_code == 200
    assert buyer.preview(private).status_code == 404
    assert admin.preview(first).status_code == 200
    token = buyer.preview(first).json()["preview_token"]
    payload = {"name": "Demo", "preview_token": token}
    assert otherbuyer.request("POST", f"{BASE}/import", params={"workspace_id": first}, json=payload).status_code == 404
    assert admin.request("POST", f"{BASE}/import", params={"workspace_id": second}, json=payload).status_code == 404
    assert buyer.request("POST", f"{BASE}/import", params={"workspace_id": first}, headers={"Origin": ORIGIN}, json=payload).status_code == 403
    imported = buyer.request("POST", f"{BASE}/import", params={"workspace_id": first}, json=payload).json()
    assert admin.request("GET", f"{BASE}/{imported['id']}", params={"workspace_id": second}).status_code == 404
    assert admin.request("GET", BASE, params={"workspace_id": second}).json()["total"] == 0
    assert viewer.request("POST", f"{BASE}/import", params={"workspace_id": first}, json=payload).status_code == 403


def test_expired_preview_and_pagination(clients, bom_setup, test_engine):
    workspace = bom_setup[0]
    client = clients("buyer")
    token = client.preview(workspace).json()["preview_token"]
    with Session(test_engine) as db:
        db.execute(update(BomImportPreview).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        db.commit()
    assert client.request("POST", f"{BASE}/import", params={"workspace_id": workspace}, json={
        "name": "Expired", "preview_token": token,
    }).status_code == 404
    for name in ("Demo 1", "Demo 2"):
        token = client.preview(workspace).json()["preview_token"]
        assert client.request("POST", f"{BASE}/import", params={"workspace_id": workspace}, json={
            "name": name, "preview_token": token,
        }).status_code == 201
    page = client.request("GET", BASE, params={"workspace_id": workspace, "limit": 1, "offset": 1}).json()
    assert page["total"] == 2 and len(page["items"]) == 1
    assert client.request("GET", BASE, params={"workspace_id": workspace, "limit": 101}).status_code == 422
