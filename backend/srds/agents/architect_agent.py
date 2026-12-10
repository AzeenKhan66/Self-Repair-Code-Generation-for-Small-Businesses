import re

from backend.srds.agents.blueprint_contract import Blueprint, Column, Reference, api_contract, postgres_schema
from backend.srds.project_scope import excluded_features


DOMAINS = {
    "booking": {
        "appointments": (
            r"\b(?:appointments?|reservations?|bookings?)\b",
            [
                Column(name="slot_id", type="uuid", references=Reference(table="time_slots")),
                Column(name="customer_reference", type="text"),
                Column(name="status", type="text"),
            ],
        ),
        "time_slots": (
            r"\b(?:slots?|availability|schedules?)\b",
            [Column(name="starts_at", type="timestamptz"), Column(name="ends_at", type="timestamptz")],
        ),
    },
    "inventory": {
        "products": (
            r"\b(?:products?|skus?|items?)\b",
            [Column(name="sku", type="text"), Column(name="name", type="text")],
        ),
        "stock_movements": (
            r"\b(?:stock|inventory|adjustments?|movements?|quantity|quantities)\b",
            [
                Column(name="product_id", type="uuid", references=Reference(table="products")),
                Column(name="quantity_delta", type="integer"),
                Column(name="recorded_at", type="timestamptz", generated=True),
            ],
        ),
    },
}
ACTIONS = [
    (r"\b(?:show|list|view|display|read|track|manage|search|browse|see)\b", "GET"),
    (r"\b(?:create|request|add|record|register|manage|schedule|reserve|receive|book)\b", "POST"),
    (r"\b(?:edit|update|adjust|reschedule|cancel|approve|reject|decline|manage)\b", "PATCH"),
    (r"\b(?:delete|remove)\b", "DELETE"),
]
CONSTRAINTS = {
    "booking": [
        (r"\b(?:prevent|avoid|reject|block|disallow|no|must not|cannot)\b.*(?:double.book|overlap.*same (?:time )?slot)",
         "appointments", "unique_slot", "Prevent overlapping active appointments for the same slot."),
    ],
    "inventory": [
        (r"unique\s+sku|sku.*unique", "products", "unique_sku", "Enforce a unique SKU per product."),
        (r"\b(?:prevent|avoid|reject|block|disallow|never|cannot|must not|do not|no)\b.*(?:negative stock|below zero)",
         "stock_movements", "nonnegative_stock", "Reject adjustments that would reduce available stock below zero."),
    ],
}
PROHIBITION = re.compile(r"\b(?:prevent|avoid|block|disallow|never|cannot|must not|should not|do not|don't|no)\b", re.I)
CROSS_SLOT = re.compile(r"\b(?:across|different|separate|partially overlapping)\b.*\bslots?\b", re.I)
ACCESS_RULE = re.compile(r"\bonly\s+(?:(?:the|signed-in)\s+)?(?:staff|admins?|administrators?|managers?|customers?|patients?)\b", re.I)
ID = Column(name="id", type="uuid", primary_key=True, generated=True)


def build_architecture(kind, requirements):
    domain = DOMAINS[kind]
    tables = {}
    routes = {}
    pages = {}
    decisions = []
    constraints = {}

    for requirement in requirements:
        source = requirement["id"]
        text = requirement["text"]
        intent = text.split("\nAcceptance:", 1)[0]
        if excluded := excluded_features(intent):
            decisions.append({
                "requirement_id": source, "text": text,
                "reason": f"{', '.join(excluded)} is outside the fixed application template.",
            })
            continue
        if ACCESS_RULE.search(intent):
            decisions.append({
                "requirement_id": source, "text": text,
                "reason": "Define and implement the required user roles before sharing this application.",
            })
            continue
        matched_rules = [
            (table, code, rule) for pattern, table, code, rule in CONSTRAINTS[kind]
            if re.search(pattern, intent, re.I)
            and not (code == "unique_slot" and CROSS_SLOT.search(intent))
        ]
        for table, code, rule in matched_rules:
            tables.setdefault(table, set()).add(source)
            constraints.setdefault((table, code, rule), set()).add(source)
        entities = [
            (match.start(), name) for name, (pattern, _) in domain.items()
            if (match := re.search(pattern, intent, re.I))
        ]
        methods = {method for pattern, method in ACTIONS if re.search(pattern, intent, re.I)}
        if PROHIBITION.search(intent):
            methods.clear()
        if not entities or not methods:
            if not matched_rules:
                decisions.append({
                    "requirement_id": source, "text": text,
                    "reason": "Define the exact rule, scope, or permission before implementing this requirement.",
                })
            continue

        _, entity = min(entities)
        if entity == "stock_movements":
            if "DELETE" in methods:
                decisions.append({
                    "requirement_id": source, "text": text,
                    "reason": "Stock history is append-only. Define a compensating adjustment instead.",
                })
                methods.remove("DELETE")
            if "PATCH" in methods:
                methods.remove("PATCH")
                methods.add("POST")
        if not methods:
            continue

        tables.setdefault(entity, set()).add(source)
        path = "/" + entity.replace("_", "-")
        pages.setdefault(path, set()).add(source)
        for method in methods:
            suffix = "/{id}" if method in {"PATCH", "DELETE"} else ""
            routes.setdefault((method, "/api" + path + suffix), set()).add(source)

    for name, sources in list(tables.items()):
        for column in domain[name][1]:
            if column.references:
                tables.setdefault(column.references.table, set()).update(sources)

    validated = Blueprint.model_validate({
        "tables": [
            {"name": name, "columns": [ID, *domain[name][1]], "requirement_ids": sorted(sources)}
            for name, sources in sorted(tables.items())
        ],
        "routes": [
            {"method": method, "path": path, "requirement_ids": sorted(sources)}
            for (method, path), sources in sorted(routes.items())
        ],
        "pages": [{"path": path, "requirement_ids": sorted(sources)} for path, sources in sorted(pages.items())],
        "constraints": [
            {"table": table, "code": code, "rule": rule, "requirement_ids": sorted(sources)}
            for (table, code, rule), sources in sorted(constraints.items())
        ],
        "open_questions": decisions,
    })
    return {
        **validated.model_dump(mode="json"),
        "version": 2,
        "traceability": validated.requirement_trace(requirements),
        "sql": postgres_schema(validated),
        "openapi": api_contract(validated, kind),
    }
