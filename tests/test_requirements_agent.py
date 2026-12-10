from backend.srds.agents.requirements_agent import LocalRequirements


def test_extraction_uses_actual_brief_and_classifies_requirements():
    agent = LocalRequirements()
    results = agent.assess(
        "inventory", "Build an inventory app. Track ceramic tiles and show SKU counts; notify staff about low stock."
    )
    assert [row["text"] for row in results] == [
        "Track ceramic tiles.", "Show SKU counts.", "Notify staff about low stock."
    ]
    assert results[0]["category"] == "data"
    assert results[-1]["ambiguous"]
    assert results[-1]["question"] == "How many items count as low stock?"


def test_a_concrete_threshold_does_not_trigger_clarification():
    rows = LocalRequirements().assess("inventory", "Notify staff about low stock below 5 units.")
    assert not rows[0]["ambiguous"]
