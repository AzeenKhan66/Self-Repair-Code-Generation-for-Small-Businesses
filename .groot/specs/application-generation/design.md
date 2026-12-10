# Design — Application generation

The Developer Agent packages reusable FastAPI and React templates with the validated blueprint, PostgreSQL DDL, and Compose files. The backend registers only the operations in the API contract and validates each request against the corresponding write schema. SQL identifiers come from the validated model, and inputs use query parameters. PostgreSQL runs on a private Compose network. The browser reaches the staging app through loopback.

The download includes original requirement IDs, mappings, and open decisions. Adding a new supported capability extends the local feature mapping and its tests. The generator never executes exported application code on the host.
