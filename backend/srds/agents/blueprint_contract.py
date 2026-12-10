from typing import Annotated, Literal
import re

from pydantic import BaseModel, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=63)]
DataType = Literal["uuid", "text", "integer", "timestamptz"]
Method = Literal["GET", "POST", "PATCH", "DELETE"]
FORMATS = {
    "uuid": {"type": "string", "format": "uuid"},
    "text": {"type": "string", "minLength": 1},
    "integer": {"type": "integer"},
    "timestamptz": {"type": "string", "format": "date-time"},
}
APPOINTMENT_STATUSES = ["pending", "confirmed", "declined", "cancelled"]
RULE_TABLES = {"unique_slot": "appointments", "unique_sku": "products", "nonnegative_stock": "stock_movements"}


class Reference(BaseModel):
    table: Identifier
    column: Identifier = "id"


class Column(BaseModel):
    name: Identifier
    type: DataType
    nullable: bool = False
    primary_key: bool = False
    references: Reference | None = None
    generated: bool = False


class Table(BaseModel):
    name: Identifier
    columns: list[Column]
    requirement_ids: list[str]


class Route(BaseModel):
    method: Method
    path: str
    requirement_ids: list[str]


class Page(BaseModel):
    path: str
    requirement_ids: list[str]


class Rule(BaseModel):
    table: Identifier
    code: Literal["unique_slot", "unique_sku", "nonnegative_stock"]
    rule: str
    requirement_ids: list[str]


class Decision(BaseModel):
    requirement_id: str
    text: str
    reason: str


class Blueprint(BaseModel):
    tables: list[Table]
    routes: list[Route]
    pages: list[Page]
    constraints: list[Rule]
    open_questions: list[Decision]

    @model_validator(mode="after")
    def validate_links(self):
        tables = {table.name: table for table in self.tables}
        if len(tables) != len(self.tables):
            raise ValueError("Duplicate table name")
        for table in self.tables:
            columns = {column.name: column for column in table.columns}
            if len(columns) != len(table.columns) or sum(c.primary_key for c in table.columns) != 1:
                raise ValueError(f"Invalid columns or primary key for {table.name}")
            key = columns.get("id")
            if not key or not (key.primary_key and key.generated and key.type == "uuid" and not key.nullable):
                raise ValueError(f"{table.name} requires a generated UUID id as its primary key")
            for column in table.columns:
                if column.references:
                    target = tables.get(column.references.table)
                    if not target or not any(
                        item.name == column.references.column
                        and item.primary_key and item.type == column.type for item in target.columns
                    ):
                        raise ValueError(f"Invalid foreign key {table.name}.{column.name}")
        if len({(route.method, route.path) for route in self.routes}) != len(self.routes):
            raise ValueError("Duplicate API operation")
        for route in self.routes:
            if not re.fullmatch(r"/api/[a-z][a-z0-9-]*(?:/\{id\})?", route.path):
                raise ValueError(f"Invalid API operation {route.path}")
            table = tables.get(route.path.split("/")[2].replace("-", "_"))
            suffix = "/{id}" if route.method in {"PATCH", "DELETE"} else ""
            if table is None or route.path != f"/api/{table.name.replace('_', '-')}{suffix}":
                raise ValueError(f"Invalid API operation {route.path}")
        if len({page.path for page in self.pages}) != len(self.pages):
            raise ValueError("Duplicate page path")
        for page in self.pages:
            if page.path not in {"/" + table.name.replace("_", "-") for table in self.tables}:
                raise ValueError(f"Invalid page path {page.path}")
        if any(rule.table not in tables or rule.table != RULE_TABLES[rule.code] for rule in self.constraints):
            raise ValueError("Unknown rule table")
        return self

    def requirement_trace(self, requirements):
        output = []
        by_id = {}
        for row in requirements:
            entry = {
                "requirement_id": row["id"], "text": row["text"], "status": "needs_decision",
                "tables": [], "routes": [], "pages": [], "rules": [],
            }
            if row["id"] in by_id:
                raise ValueError("Duplicate requirement ID")
            by_id[row["id"]] = entry
            output.append(entry)

        artifacts = {
            "tables": [(item.name, item.requirement_ids) for item in self.tables],
            "routes": [(f"{item.method} {item.path}", item.requirement_ids) for item in self.routes],
            "pages": [(item.path, item.requirement_ids) for item in self.pages],
            "rules": [(item.rule, item.requirement_ids) for item in self.constraints],
        }
        for key, links in artifacts.items():
            for label, source_ids in links:
                if not source_ids or not set(source_ids) <= by_id.keys():
                    raise ValueError("Artifact references an unknown requirement")
                for source in source_ids:
                    by_id[source][key].append(label)
                    by_id[source]["status"] = "mapped"
        for decision in self.open_questions:
            if decision.requirement_id not in by_id:
                raise ValueError("Open decision references an unknown requirement")
            entry = by_id[decision.requirement_id]
            entry["status"] = "needs_decision"
            entry["reason"] = decision.reason
        return output


def postgres_schema(blueprint):
    remaining = {table.name: table for table in blueprint.tables}
    emitted = set()
    statements = ["BEGIN;"]
    while remaining:
        ready = [
            table for table in remaining.values()
            if all(not column.references or column.references.table in emitted for column in table.columns)
        ]
        if not ready:
            raise ValueError("Cyclic table dependencies")
        for table in ready:
            fields = []
            for col in table.columns:
                parts = [f'"{col.name}"', col.type]
                if col.primary_key:
                    parts.append("PRIMARY KEY")
                elif not col.nullable:
                    parts.append("NOT NULL")
                if col.generated and col.type == "uuid":
                    parts.append("DEFAULT gen_random_uuid()")
                if col.generated and col.type == "timestamptz":
                    parts.append("DEFAULT CURRENT_TIMESTAMP")
                if table.name == "appointments" and col.name == "status":
                    parts.append("DEFAULT 'pending'")
                if col.references:
                    parts.append(f'REFERENCES "{col.references.table}" ("{col.references.column}")')
                fields.append(" ".join(parts))
            if table.name == "time_slots":
                fields.append('CHECK ("ends_at" > "starts_at")')
            if table.name == "appointments":
                values = ", ".join(f"'{status}'" for status in APPOINTMENT_STATUSES)
                fields.append(f'CHECK ("status" IN ({values}))')
            rows = ",\n  ".join(fields)
            statements.append(f'CREATE TABLE "{table.name}" (\n  {rows}\n);')
            emitted.add(table.name)
            del remaining[table.name]
    rules = {rule.code for rule in blueprint.constraints}
    if "unique_sku" in rules:
        statements.append('CREATE UNIQUE INDEX "products_unique_sku" ON "products" ("sku");')
    if "unique_slot" in rules:
        statements.append(
            'CREATE UNIQUE INDEX "appointments_active_slot" ON "appointments" ("slot_id")\n'
            '  WHERE "status" IN (\'pending\', \'confirmed\');'
        )
    if "nonnegative_stock" in rules:
        statements.append(
            '-- Enforce the stock balance invariant inside the adjustment transaction.\n'
            '-- Lock the product row before summing movements and inserting an adjustment.'
        )
    return "\n\n".join([*statements, "COMMIT;", ""])


def contract_schema(table, mode):
    columns = [
        col for col in table.columns
        if mode == "read" or (not col.generated and not (
            mode == "write" and table.name == "appointments" and col.name == "status"
        ))
    ]
    schema = {"type": "object", "properties": {
        col.name: FORMATS[col.type] if not col.nullable else {"anyOf": [FORMATS[col.type], {"type": "null"}]}
        for col in columns
    }, "additionalProperties": False}
    if table.name == "appointments" and "status" in schema["properties"]:
        schema["properties"]["status"] = {"type": "string", "enum": APPOINTMENT_STATUSES}
    if mode == "patch":
        schema["minProperties"] = 1
    else:
        schema["required"] = [col.name for col in columns if not col.nullable]
    return schema


def api_contract(blueprint, kind):
    paths = {}
    schemas = {}
    tables = {table.name: table for table in blueprint.tables}
    for route in blueprint.routes:
        resource = route.path.split("/")[2].replace("-", "_")
        table = tables[resource]
        method = route.method
        read_name = f"{resource}_read"
        schemas[read_name] = contract_schema(table, "read")
        resource_ref = {"$ref": f"#/components/schemas/{read_name}"}
        error_ref = {"$ref": "#/components/schemas/Error"}
        success = {"GET": "200", "POST": "201", "PATCH": "200", "DELETE": "204"}[method]
        payloads = {
            "GET": {
                "type": "object", "required": ["items", "next_cursor"],
                "properties": {"items": {"type": "array", "items": resource_ref}, "next_cursor": {"type": ["string", "null"]}},
            },
            "POST": resource_ref, "PATCH": resource_ref,
        }
        operation = {
            "operationId": f"{method.lower()}_{resource}", "x-requirement-ids": route.requirement_ids,
            "responses": {success: {"description": "Success"}},
        }
        if method in payloads:
            operation["responses"][success]["content"] = {"application/json": {"schema": payloads[method]}}
        if method == "GET":
            operation["parameters"] = [
                {"name": "limit", "in": "query", "schema": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25}},
                {"name": "cursor", "in": "query", "schema": {"type": "string"}},
            ]
            if resource == "products":
                operation["parameters"].append({"name": "sku", "in": "query", "schema": FORMATS["text"]})
            if resource == "time_slots":
                operation["parameters"].append({
                    "name": "available_only", "in": "query", "schema": {"type": "boolean", "default": True},
                    "description": "Exclude slots with pending or confirmed appointments.",
                })
        if method in {"PATCH", "DELETE"}:
            operation["parameters"] = [{"name": "id", "in": "path", "required": True, "schema": FORMATS["uuid"]}]
            operation["responses"]["404"] = {"description": "Resource not found", "content": {"application/json": {"schema": error_ref}}}
        if method in {"POST", "PATCH"}:
            mode = "write" if method == "POST" else "patch"
            name = f"{resource}_{mode}"
            schemas[name] = contract_schema(table, mode)
            operation["requestBody"] = {"required": True, "content": {
                "application/json": {"schema": {"$ref": f"#/components/schemas/{name}"}}
            }}
            operation["responses"]["422"] = {"description": "Invalid input", "content": {"application/json": {"schema": error_ref}}}
            if any(rule.table == resource for rule in blueprint.constraints):
                operation["responses"]["409"] = {"description": "Business rule conflict", "content": {
                    "application/json": {"schema": error_ref}
                }}
        paths.setdefault(route.path, {})[method.lower()] = operation
    schemas["Error"] = {"type": "object", "required": ["detail"], "properties": {"detail": {"type": "string"}}}
    return {"openapi": "3.1.0", "info": {"title": f"SRDS {kind.title()} API", "version": "0.1.0"},
            "paths": paths, "components": {"schemas": schemas}}
