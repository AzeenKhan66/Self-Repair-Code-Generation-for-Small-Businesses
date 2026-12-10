import re

DOMAIN_GUIDANCE = {
    "booking": (
        "Appointment and reservation CRUD. Think about customers, staff, time slots, availability, "
        "booking status, cancellation, rescheduling, and conflicts for the same slot. "
        "Clarify who performs an action, the status transition, the time rule, or the conflict behavior "
        "only when the brief leaves a decision open."
    ),
    "inventory": (
        "Product and stock CRUD. Think about products, SKUs, stock receipts and adjustments, "
        "stock movement history, search, quantities, and low-stock thresholds. "
        "Clarify actor permissions, units, thresholds, or behavior when stock would drop below zero "
        "only when the brief leaves a decision open."
    ),
}
COMMON_SCOPE = (
    "The platform generates one CRUD web application on a fixed FastAPI, React, and PostgreSQL template. "
    "Only Booking and Inventory are supported. Exclude third-party integrations, messaging gateways, "
    "payments, email, production deployment, and requests to switch the technology stack."
)
UNSUPPORTED_PROJECT = re.compile(
    r"^\s*(?:(?:i\s+(?:want|need)(?:\s+to\s+(?:build|make|create))?|"
    r"(?:please\s+)?(?:build|create|make|design|develop))\s+)?"
    r"(?:(?:a|an|the|simple|basic|new)\s+)*"
    r"(?:chat|messaging|social media|e[- ]?commerce|online store|weather|banking|accounting|payroll|portfolio|game|video streaming)"
    r"(?:\s+(?:web|mobile))?\s+(?:app(?:lication)?|platform|website|system|generator)\b",
    re.I,
)
EXPLICIT_DOMAIN = re.compile(
    r"\b(?:build|create|make|design|develop|need|want)\s+(?:(?:a|an|the|simple|new)\s+)*"
    r"(inventory|booking|appointment|reservation|stock management)"
    r"\s+(?:(?:management|web)\s+)*(?:app(?:lication)?|system|platform)\b",
    re.I,
)
EXPLICIT_PURPOSE = re.compile(
    r"^\s*(?:please\s+)?(?:build|create|make|design|develop|i (?:want|need))\b[^.!?\n]{0,80}"
    r"\b(?:app(?:lication)?|platform|website|system)\b",
    re.I,
)
DOMAIN_WORDS = re.compile(
    r"\b(?:bookings?|appointments?|reservations?|inventory|skus?|stock|time slots?|warehouses?)\b", re.I,
)
EXCLUDED_FEATURES = (
    (re.compile(r"\b(?:whatsapp|telegram|twilio|sms|messaging gateway)\b", re.I), "External messaging"),
    (re.compile(r"\b(?:payment(?:s| gateway)?|stripe|paypal|checkout)\b", re.I), "Payments"),
    (re.compile(r"\b(?:e[- ]?mail|smtp)\b(?:\s+(?:delivery|notifications?|service|provider|integration|confirmations?))|"
                r"\b(?:send|deliver|automate)\b.{0,28}\b(?:emails?|e-mail)\b", re.I), "Email delivery"),
    (re.compile(r"\b(?:third[- ]party (?:apis?|integrations?)|external (?:apis?|integrations?))\b", re.I), "Third-party integrations"),
    (re.compile(r"\b(?:production deployment|deploy (?:it )?to production)\b", re.I), "Production deployment"),
    (re.compile(r"\b(?:use|using|built (?:on|with))\s+(?:django|flask|laravel|mongodb|firebase|flutter|rails)\b", re.I), "Alternative technology stack"),
)


def scope_error(kind, brief):
    if UNSUPPORTED_PROJECT.match(brief):
        return "This generator supports Booking and Inventory CRUD web applications. Describe a project in one of those two types."
    explicit = EXPLICIT_DOMAIN.search(brief)
    if explicit:
        named = "inventory" if explicit.group(1).casefold() in {"inventory", "stock management"} else "booking"
        if named != kind:
            return f"This brief describes a {named.title()} application. Select {named.title()} or revise the brief."
    elif EXPLICIT_PURPOSE.match(brief) and not DOMAIN_WORDS.search(brief):
        return f"Add the {kind.title()} workflow to your brief so the generator can identify what the app should do."
    return None


def excluded_features(text):
    return [name for pattern, name in EXCLUDED_FEATURES if pattern.search(text)]
