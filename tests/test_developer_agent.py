import ast
from base64 import b64decode
from io import BytesIO
import json
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest

from backend.srds.server import create_app


@pytest.mark.parametrize(("kind", "brief", "path"), [
    ("booking", "Let patients request appointments. Prevent double-booking for the same slot.", "/api/appointments"),
    ("inventory", "Register products by SKU. Record stock adjustments. Prevent negative stock.", "/api/stock-movements"),
])
def test_application_bundle_from_confirmed_design(tmp_path, kind, brief, path):
    with TestClient(create_app(tmp_path / f"{kind}.sqlite")) as client:
        project = client.post("/api/projects", json={"kind": kind, "brief": brief}).json()
        url = f"/api/projects/{project['id']}"
        assert client.post(url + "/application", json={"revision": project["revision"]}).status_code == 409
        project = client.post(url + "/confirm", json={
            "revision": project["revision"], "requirements": project["requirements"],
        }).json()
        project = client.post(url + "/design", json={"revision": project["revision"]}).json()
        response = client.post(url + "/application", json={"revision": project["revision"]},
                               headers={"Accept": "application/x-ndjson"})
        events = [json.loads(line) for line in response.text.splitlines()]
        assert any(event["type"] == "progress" for event in events)
        assert events[-1]["type"] == "result"
        with ZipFile(BytesIO(b64decode(events[-1]["data"]["archive"]))) as archive:
            assert archive.testzip() is None
            assert "compose.yaml" in archive.namelist()
            assert "frontend/src.jsx" in archive.namelist()
            assert "CREATE TABLE" in archive.read("database/01-schema.sql").decode()
            assert path in json.loads(archive.read("backend/openapi.json"))["paths"]
            assert json.loads(archive.read("backend/blueprint.json"))["requirements"] == project["requirements"]
            ast.parse(archive.read("backend/app.py"))
            assert b"GROQ_API_KEY" not in archive.read(".env")
