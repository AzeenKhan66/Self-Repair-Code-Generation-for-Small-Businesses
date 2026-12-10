import json
import os
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import Body, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, ConfigDict, ValidationError, create_model
import psycopg
from psycopg import errors, sql
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent
BLUEPRINT = json.loads((ROOT / "blueprint.json").read_text())
CONTRACT = json.loads((ROOT / "openapi.json").read_text())
TABLES = {item["name"]: item for item in BLUEPRINT["tables"]}
RULES = {rule["code"] for rule in BLUEPRINT["constraints"]}
TYPES = {"uuid": UUID, "text": str, "integer": int, "timestamptz": AwareDatetime}
app = FastAPI(title=CONTRACT["info"]["title"])
app.openapi = lambda: CONTRACT


def connection():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)


def write_model(name, table, mode):
    spec = CONTRACT["components"]["schemas"].get(f"{name}_{mode}")
    if not spec:
        return None
    columns = {col["name"]: col for col in table["columns"]}
    fields = {}
    for field, definition in spec["properties"].items():
        col = columns[field]
        enum = definition.get("enum")
        field_type = Literal[tuple(enum)] if enum else TYPES[col["type"]]
        if col["nullable"]:
            field_type = field_type | None
        fields[field] = (field_type, ... if field in spec.get("required", []) else None)
    return create_model(f"{name}_{mode}", __config__=ConfigDict(extra="forbid"), **fields)


def list_route(name):
    table = sql.Identifier(name)

    def list_items(limit: int = Query(25, ge=1, le=100), cursor: UUID | None = None,
                   sku: str | None = None, available_only: bool = True):
        filters, params = [], []
        if cursor:
            filters.append(sql.SQL("item.id > %s"))
            params.append(cursor)
        if name == "products" and sku:
            filters.append(sql.SQL("item.sku = %s"))
            params.append(sku)
        if name == "time_slots" and available_only and "appointments" in TABLES:
            filters.append(sql.SQL(
                "NOT EXISTS (SELECT 1 FROM appointments WHERE slot_id = item.id AND status IN ('pending','confirmed'))"
            ))
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(filters) if filters else sql.SQL("")
        statement = sql.SQL("SELECT item.* FROM {} AS item{} ORDER BY item.id LIMIT %s").format(table, where)
        with connection() as conn:
            rows = conn.execute(statement, [*params, limit + 1]).fetchall()
        return {"items": rows[:limit], "next_cursor": str(rows[limit - 1]["id"]) if len(rows) > limit else None}

    return list_items


def mutations(name):
    table = sql.Identifier(name)
    write = write_model(name, TABLES[name], "write")
    patch = write_model(name, TABLES[name], "patch")

    def read_values(model, payload):
        try:
            return model.model_validate(payload).model_dump(exclude_unset=True)
        except ValidationError as error:
            raise HTTPException(422, detail=error.errors(include_context=False, include_input=False)) from None

    def transact(statement, params, adjustment=None):
        try:
            with connection() as conn:
                if adjustment is not None and "nonnegative_stock" in RULES:
                    product = adjustment["product_id"]
                    if not conn.execute("SELECT id FROM products WHERE id = %s FOR UPDATE", (product,)).fetchone():
                        raise HTTPException(409, "The product does not exist.")
                    balance = conn.execute(
                        "SELECT COALESCE(SUM(quantity_delta), 0) AS balance FROM stock_movements WHERE product_id = %s",
                        (product,),
                    ).fetchone()["balance"]
                    if balance + adjustment["quantity_delta"] < 0:
                        raise HTTPException(409, "This adjustment would make stock negative.")
                row = conn.execute(statement, params).fetchone()
                if row is None:
                    raise HTTPException(404, "Record not found.")
                return row
        except (errors.UniqueViolation, errors.ForeignKeyViolation, errors.CheckViolation) as error:
            raise HTTPException(409, "This change conflicts with an existing record or project rule.") from error

    def create_item(payload: dict = Body(...)):
        values = read_values(write, payload)
        columns = sql.SQL(", ").join(map(sql.Identifier, values))
        markers = sql.SQL(", ").join(sql.Placeholder() for _ in values)
        statement = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(table, columns, markers)
        return transact(statement, list(values.values()), values if name == "stock_movements" else None)

    def update_item(id: UUID, payload: dict = Body(...)):
        values = read_values(patch, payload)
        if not values:
            raise HTTPException(422, "Enter at least one value.")
        assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(key)) for key in values)
        statement = sql.SQL("UPDATE {} SET {} WHERE id = %s RETURNING *").format(table, assignments)
        return transact(statement, [*values.values(), id])

    def delete_item(id: UUID):
        transact(sql.SQL("DELETE FROM {} WHERE id = %s RETURNING id").format(table), [id])
        return Response(status_code=204)

    return {"POST": create_item, "PATCH": update_item, "DELETE": delete_item}


for route in BLUEPRINT["routes"]:
    name = route["path"].split("/")[2].replace("-", "_")
    method = route["method"]
    handler = list_route(name) if method == "GET" else mutations(name)[method]
    app.add_api_route(route["path"], handler, methods=[method],
                      status_code={"GET": 200, "POST": 201, "PATCH": 200, "DELETE": 204}[method])


@app.get("/api/workspace")
def workspace():
    return BLUEPRINT


frontend = ROOT / "dist"
if frontend.is_dir():
    def page():
        return FileResponse(frontend / "index.html")

    for planned_page in BLUEPRINT["pages"]:
        app.add_api_route(planned_page["path"], page, include_in_schema=False)
    app.mount("/", StaticFiles(directory=frontend, html=True), name="staging-ui")
