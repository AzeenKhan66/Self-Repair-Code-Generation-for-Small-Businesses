# Design — Architecture blueprint

React invokes the architecture command after confirmation. FastAPI checks the stage and project revision. LangGraph calls the local domain mapper and checkpoints the result. The artifact contains schema fields, routes, pages, constraints, and open decisions. Each mapped item keeps the source requirement IDs. The browser exports the persisted artifact with its input requirements as JSON.

Booking rules map appointments and available time slots. Inventory rules map products and stock movements. Unmapped requirements appear as open decisions before implementation.

The local mapper validates a typed blueprint before persisting it. PostgreSQL DDL and the OpenAPI 3.1 subset are derived from that same blueprint. The review screen presents searchable source IDs with their coverage and file export actions. Existing saved blueprints remain readable.

The booking schema uses a partial unique index for active appointments sharing a slot. The inventory schema enforces SKU uniqueness with a unique index and records negative-balance prevention as a transaction rule. [PostgreSQL partial indexes](https://www.postgresql.org/docs/16/indexes-partial.html)

API paths use an OpenAPI 3.1 contract with method-specific schemas and response codes. [OpenAPI 3.1 specification](https://spec.openapis.org/oas/v3.1.0.html)
