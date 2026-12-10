import json
from threading import Lock

import httpx
from fastapi.testclient import TestClient

from backend.srds.inference import agreement
from backend.srds.inference.agreement import explain_reading, matches, sample_agreement
from backend.srds.server import create_app, public
from backend.srds.workflow.project_stream import publisher


def test_alignment_preserves_numeric_limits_and_negation():
    assert matches("Allow cancellations before 24 hours.", "Allow cancellation before 24 hours.")
    assert not matches("Allow cancellation before 24 hours.", "Allow cancellation before 2 hours.")
    assert not matches("Allow cancellation before 24 hours.", "Do not allow cancellation before 24 hours.")
    original = "Allow cancellation before 24 hours."
    changed = "Allow cancellation before 2 hours."
    assert explain_reading(original, [changed]) == {
        "reading_text": changed, "reason": "The numbers differ. Original: 24. Reading: 2.",
    }
    assert "restrictive wording" in explain_reading(original, ["Do not allow cancellation before 24 hours."])["reason"]
    assert "too few key terms" in explain_reading(original, ["Staff review cancellation every 24 hours."])["reason"]


def test_failed_interpretation_retries_individually(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "synthetic-test-key")
    formats = []
    lock = Lock()

    def post(url, **kwargs):
        with lock:
            formats.append(kwargs["json"]["response_format"]["type"])
            first = len(formats) == 1
        content = '{"requirements":' if first else '{"requirements":["Show available time slots."]}'
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(agreement.httpx, "post", post)
    events = []
    token = publisher.set(events.append)
    try:
        samples = sample_agreement("booking", "Show available time slots.")
    finally:
        publisher.reset(token)
    assert samples == [["Show available time slots."] for _ in range(5)]
    previews = [event["data"]["readings"] for event in events if event["type"] == "preview"]
    assert [sum(reading is not None for reading in preview) for preview in previews] == list(range(6))
    assert previews[-1] == samples
    assert formats.count("json_schema") == 5
    assert formats.count("json_object") == 1


def test_contrast_between_unanimity_and_low_agreement(tmp_path):
    def sampler(kind, brief):
        samples = [["Let clients request appointments."] for _ in range(5)]
        for sample in samples[:2]:
            sample.append("Let staff manage available slots.")
        return samples

    with TestClient(create_app(tmp_path / "agreement.sqlite", agreement_sampler=sampler)) as client:
        response = client.post("/api/projects", json={
            "kind": "booking", "brief": "Let clients request appointments. Let staff manage available slots.",
            "agreement_check": True,
        })
        project = response.json()
        assert project["stage"] == "clarification"
        assert project["requirements"][0]["status"] == "ready"
        assert project["requirements"][1]["agreement"] == {"matches": 2, "total": 5}
        assert project["requirements"][1]["status"] == "needs_clarification"
        assert project["agreement_metrics"]["consensus_matches"] == 1
        assert project["agreement_metrics"]["single_sample_matches"] == 2
        metrics = project["agreement_metrics"]
        assert len(metrics["readings"]) == 5
        comparison = metrics["comparisons"][1]
        assert comparison["id"] == "R2"
        assert comparison["text"] == "Let staff manage available slots."
        assert comparison["matches"] == [True, True, False, False, False]
        assert comparison["details"][0] == {"reading_text": comparison["text"], "reason": None}
        assert comparison["details"][2] == {
            "reading_text": None, "reason": "This reading did not extract a comparable requirement.",
        }
        assert client.get(f"/api/projects/{project['id']}").json()["agreement_metrics"] == metrics
        legacy = {**metrics, "comparisons": [
            {key: value for key, value in row.items() if key != "details"} for row in metrics["comparisons"]
        ]}
        assert public({"agreement_metrics": legacy})["agreement_metrics"] == metrics


def test_late_agreement_preserves_review_edits_and_routes_to_clarification(tmp_path):
    def sampler(kind, brief):
        return [["Let clients request appointments."] for _ in range(5)]

    with TestClient(create_app(tmp_path / "late-agreement.sqlite", agreement_sampler=sampler)) as client:
        project = client.post("/api/projects", json={
            "kind": "booking", "brief": "Let clients request appointments. Let staff manage available slots.",
        }).json()
        assert project["stage"] == "review"
        assert not project["agreement_metrics"]
        url = f"/api/projects/{project['id']}"
        response = client.post(url + "/agreement", json={
            "revision": project["revision"],
            "requirements": [
                {"id": "R1", "text": "Let signed-in clients request appointments."},
                {"id": "R2", "text": "Let staff manage available slots."},
                {"text": "Only staff can decline appointments."},
            ],
        })
        assert response.status_code == 200
        result = response.json()
        assert result["stage"] == "clarification"
        assert result["requirements"][0]["status"] == "client_edited"
        assert result["requirements"][1]["agreement"] == {"matches": 0, "total": 5}
        assert result["requirements"][1]["status"] == "needs_clarification"
        assert result["requirements"][2]["text"] == "Only staff can decline appointments."
        assert client.get(url).json() == result


def test_validation_repairs_only_failing_rule(tmp_path):
    def sandbox(code, tests):
        assert '"requirement_ids": ["R1"]' in tests
        passed = "if (slots.has(slot))" in code
        return [{"rule": "unique_slot", "requirement_ids": ["R1"], "passed": passed}]

    with TestClient(create_app(tmp_path / "validation.sqlite", sandbox=sandbox)) as client:
        project = client.post("/api/projects", json={
            "kind": "booking", "brief": "Prevent double-booking for the same slot.",
        }).json()
        url = f"/api/projects/{project['id']}"
        assert client.post(url + "/validate", json={"revision": project["revision"]}).status_code == 409
        project = client.post(url + "/confirm", json={
            "revision": project["revision"], "requirements": project["requirements"],
        }).json()
        project = client.post(url + "/design", json={"revision": project["revision"]}).json()
        project = client.post(url + "/validate", json={"revision": project["revision"]}).json()
        validation = project["validation"]
        assert validation["status"] == "passed"
        assert validation["repair_cycles"] == 1
        assert validation["covered_requirements"] == ["R1"]
        assert [run["results"][0]["passed"] for run in validation["runs"]] == [False, True]
        assert client.get(url).json()["validation"] == validation


def test_stream_reports_progress_then_result_and_preserves_errors(tmp_path):
    headers = {"Accept": "application/x-ndjson"}
    with TestClient(create_app(tmp_path / "stream.sqlite")) as client:
        with client.stream("POST", "/api/projects", headers=headers, json={
            "kind": "booking", "brief": "Let clients request appointments.",
        }) as response:
            events = [json.loads(line) for line in response.iter_lines()]
            assert response.headers["content-type"] == "application/x-ndjson"
            assert events[0]["type"] == "progress"
            assert events[-1]["type"] == "result"
            assert events[-1]["status"] == 201
            assert events[-1]["data"]["stage"] == "review"
        invalid = client.post("/api/projects", headers=headers, json={"kind": "booking", "brief": ""})
        error = json.loads(invalid.text)
        assert error["type"] == "error"
        assert error["status"] == 422
