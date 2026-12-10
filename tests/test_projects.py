import sqlite3

from fastapi.testclient import TestClient

from backend.srds.server import create_app


def test_delete_and_restore_projects_in_an_existing_catalog(tmp_path):
    database = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE project_catalog (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, title TEXT NOT NULL)")
    with TestClient(create_app(database)) as client:
        project = client.post("/api/projects", json={
            "kind": "booking", "brief": "Let staff show clinic appointments.",
        }).json()
        url = f"/api/projects/{project['id']}"
        assert client.post(url + "/delete", json={}).json()["deleted"] is True
        assert client.get("/api/projects").json() == []
        assert client.get(url).status_code == 404
        assert client.get("/api/projects?deleted=true").json()[0]["id"] == project["id"]
        assert client.post(url + "/restore", json={}).json()["deleted"] is False
        assert client.get(url).json() == project
        assert client.get("/api/projects?deleted=true").json() == []


def test_real_inventory_workflow_persists(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    database = tmp_path / "studio.sqlite"
    with TestClient(create_app(database)) as client:
        assert client.post("/api/projects", json={"kind": "booking", "brief": " "}).status_code == 422
        response = client.post("/api/projects", json={
            "kind": "inventory", "brief": "Track products. Notify staff when stock is low.",
        })
        assert response.status_code == 201
        project = response.json()
        assert project["mode"] == "local"
        assert project["stage"] == "clarification"
        url = f"/api/projects/{project['id']}"
        answer = {"revision": project["revision"], "answer": "Notify staff below 5 units."}
        response = client.post(url + "/answer", json=answer)
        assert response.status_code == 200
        assert client.post(url + "/answer", json=answer).status_code == 409
        project = response.json()
        assert project["stage"] == "review"
        assert project["requirements"][0]["text"] == "Track products."
        assert "below 5 units" in project["requirements"][1]["text"]
        response = client.post(url + "/confirm", json={
            "revision": project["revision"], "requirements": [{"text": "Track every SKU."}],
        })
        project = response.json()
        assert project["stage"] == "confirmed"
        assert project["clarifications"][0]["answer"] == answer["answer"]
    with TestClient(create_app(database)) as client:
        assert client.get(url).json() == project
        assert len(client.get("/api/projects").json()) == 1


def test_booking_can_go_directly_to_review(tmp_path):
    with TestClient(create_app(tmp_path / "booking.sqlite")) as client:
        response = client.post("/api/projects", json={
            "kind": "booking", "brief": "Allow cancellations up to 24 hours before a booking.",
        })
        assert response.json()["stage"] == "review"
        assert all("cancel or reschedule" not in text for text in response.json()["suggestions"])
        assert client.get("/api/projects/missing").status_code == 404


def test_booking_suggestions_stay_separate_from_extraction(tmp_path):
    with TestClient(create_app(tmp_path / "suggestions.sqlite")) as client:
        project = client.post("/api/projects", json={
            "kind": "booking",
            "brief": "Let patients request an appointment and let staff manage available time slots.",
        }).json()
        assert len(project["requirements"]) == 2
        assert len(project["suggestions"]) == 4
        confirmed = client.post(f"/api/projects/{project['id']}/confirm", json={
            "revision": project["revision"], "requirements": project["requirements"],
        }).json()
        assert len(confirmed["requirements"]) == 2


def test_browser_origin_is_checked(tmp_path):
    with TestClient(create_app(tmp_path / "origin.sqlite")) as client:
        result = client.post("/api/projects", json={"kind": "booking", "brief": "Allow appointments."},
                             headers={"Origin": "https://example.com"})
        assert result.status_code == 403
        assert client.get("/api/projects").json() == []


def test_architecture_requires_confirmation_and_survives_restart(tmp_path):
    database = tmp_path / "design.sqlite"
    with TestClient(create_app(database)) as client:
        project = client.post("/api/projects", json={
            "kind": "booking", "brief": "Let patients request appointments. Use a payment gateway.",
        }).json()
        path = f"/api/projects/{project['id']}"
        assert client.post(path + "/design", json={"revision": project["revision"]}).status_code == 409
        project = client.post(path + "/confirm", json={
            "revision": project["revision"], "requirements": project["requirements"],
        }).json()
        project = client.post(path + "/design", json={"revision": project["revision"]}).json()
        design = project["architecture"]
        assert project["stage"] == "designed"
        assert {table["name"] for table in design["tables"]} == {"appointments", "time_slots"}
        assert design["routes"] == [{"method": "POST", "path": "/api/appointments", "requirement_ids": ["R1"]}]
        assert design["pages"][0]["requirement_ids"] == ["R1"]
        assert design["open_questions"][0]["requirement_id"] == "R2"
    with TestClient(create_app(database)) as client:
        assert client.get(path).json() == project


def test_inventory_architecture_maps_stock_to_products(tmp_path):
    with TestClient(create_app(tmp_path / "inventory-design.sqlite")) as client:
        project = client.post("/api/projects", json={
            "kind": "inventory", "brief": "Record stock adjustments.",
        }).json()
        path = f"/api/projects/{project['id']}"
        project = client.post(path + "/confirm", json={
            "revision": project["revision"], "requirements": project["requirements"],
        }).json()
        design = client.post(path + "/design", json={"revision": project["revision"]}).json()["architecture"]
        assert {table["name"] for table in design["tables"]} == {"products", "stock_movements"}
        assert design["routes"][0]["path"] == "/api/stock-movements"
