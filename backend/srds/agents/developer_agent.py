from io import BytesIO
import json
from pathlib import Path
import secrets
from zipfile import ZIP_DEFLATED, ZipFile

from backend.srds.workflow.project_stream import report_progress

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "generated_app"


def generate_application(project, architecture):
    if not architecture["routes"]:
        raise ValueError("This blueprint has no supported API routes to build. Review the open design decisions.")
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        report_progress("Adding the FastAPI backend and React interface.")
        for path in sorted(TEMPLATE.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(TEMPLATE).as_posix())
        report_progress("Writing the PostgreSQL schema and API contract.")
        archive.writestr("database/01-schema.sql", architecture["sql"])
        archive.writestr("backend/openapi.json", json.dumps(architecture["openapi"], indent=2))
        archive.writestr("backend/blueprint.json", json.dumps({
            "kind": project["kind"],
            "requirements": project["requirements"],
            "tables": architecture["tables"],
            "routes": architecture["routes"],
            "pages": architecture["pages"],
            "constraints": architecture["constraints"],
            "open_questions": architecture["open_questions"],
            "traceability": architecture["traceability"],
        }, indent=2))
        report_progress("Packing the staging files and setup instructions.")
        archive.writestr(".env", f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}\nAPP_PORT=8080\n")
    return output.getvalue()
