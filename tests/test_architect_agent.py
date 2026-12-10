import pytest
from pydantic import ValidationError

from backend.srds.agents.architect_agent import build_architecture
from backend.srds.agents.blueprint_contract import Blueprint


def test_booking_handoff_has_valid_foreign_key_and_openapi():
    blueprint = build_architecture("booking", [
        {"id": "R1", "text": "Let patients request appointments."},
        {"id": "R2", "text": "Prevent double-booking for the same slot."},
    ])
    tables = {table["name"]: table for table in blueprint["tables"]}
    slot_id = next(column for column in tables["appointments"]["columns"] if column["name"] == "slot_id")
    assert slot_id["references"] == {"table": "time_slots", "column": "id"}
    assert blueprint["sql"].index('CREATE TABLE "time_slots"') < blueprint["sql"].index('CREATE TABLE "appointments"')
    assert 'CREATE UNIQUE INDEX' in blueprint["sql"]
    operation = blueprint["openapi"]["paths"]["/api/appointments"]["post"]
    assert operation["x-requirement-ids"] == ["R1"]
    assert "201" in operation["responses"]
    assert "409" in operation["responses"]
    assert "requestBody" in operation
    assert {item["requirement_id"] for item in blueprint["traceability"]} == {"R1", "R2"}


def test_unmapped_external_integration_remains_open():
    blueprint = build_architecture("booking", [
        {"id": "R1", "text": "Send appointment details through the WhatsApp Business API."},
        {"id": "R2", "text": "Show available time slots."},
    ])
    assert blueprint["open_questions"][0]["requirement_id"] == "R1"
    assert blueprint["traceability"][0]["status"] == "needs_decision"
    assert "/api/time-slots" in blueprint["openapi"]["paths"]


def test_negative_instructions_do_not_expose_crud_routes():
    blueprint = build_architecture("inventory", [
        {"id": "R1", "text": "Never delete products."},
        {"id": "R2", "text": "Search products by SKU."},
    ])
    assert [route["method"] for route in blueprint["routes"]] == ["GET"]
    assert blueprint["open_questions"][0]["requirement_id"] == "R1"
    params = blueprint["openapi"]["paths"]["/api/products"]["get"]["parameters"]
    assert {parameter["name"] for parameter in params} == {"sku", "limit", "cursor"}


def test_cross_slot_overlap_does_not_claim_same_slot_coverage():
    blueprint = build_architecture("booking", [
        {"id": "R1", "text": "Prevent overlapping appointments across different slots."},
    ])
    assert blueprint["constraints"] == []
    assert blueprint["traceability"][0]["status"] == "needs_decision"


def test_invalid_foreign_key_is_rejected_before_export():
    blueprint = build_architecture("booking", [{"id": "R1", "text": "Let clients request appointments."}])
    blueprint["tables"] = [table for table in blueprint["tables"] if table["name"] != "time_slots"]
    with pytest.raises(ValidationError, match="Invalid foreign key"):
        Blueprint.model_validate(blueprint)
