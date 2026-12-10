from base64 import b64encode
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Annotated, Literal, TypedDict
from uuid import uuid4
import os
import sqlite3
from dotenv import dotenv_values

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, StringConstraints

from backend.srds.agents.requirements_agent import AGREEMENT_QUESTION, ASSUME, DEFAULT_QUESTION, REMOVE, LocalRequirements, readable_question
from backend.srds.agents.architect_agent import build_architecture
from backend.srds.agents.developer_agent import generate_application
from backend.srds.inference.groq_enhancer import ENV_FILE, Enhancement, GroqError, Line, enhance_brief
from backend.srds.inference.local_inference import selected_provider
from backend.srds.inference.agreement import SAMPLE_COUNT, THRESHOLD, compare, explain_reading, sample_agreement
from backend.srds.workflow.repair_pipeline import SandboxError, run_sandbox, validate_build
from backend.srds.workflow.project_stream import ProjectStream, report_progress
from backend.srds.project_scope import scope_error


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Kind = Literal["booking", "inventory"]
LOCAL_ORIGINS = {
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 8000)
}


def validate_mutation(request: Request):
    origin = request.headers.get("origin")
    port = request.scope["server"][1]
    loopback_origins = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")}
    if origin is not None and origin not in LOCAL_ORIGINS | loopback_origins:
        raise HTTPException(403, "This origin cannot modify the workspace.")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(415, "Send application/json.")


def validate_project_scope(kind, brief):
    if problem := scope_error(kind, brief):
        raise HTTPException(422, problem)


class BriefInput(BaseModel):
    kind: Kind
    brief: Text


class AcceptedFeature(BaseModel):
    requirement: Line
    acceptance_criterion: Line


class Brief(BriefInput):
    accepted_features: list[AcceptedFeature] = Field(default_factory=list, max_length=8)
    agreement_check: bool = False


class Answer(BaseModel):
    revision: int
    answer: Text


class RequirementEdit(BaseModel):
    id: str | None = None
    text: Text


class Confirmation(BaseModel):
    revision: int
    requirements: list[RequirementEdit]


class DesignRequest(BaseModel):
    revision: int


class State(TypedDict, total=False):
    id: str
    stage: str
    kind: Kind
    brief: str
    accepted_features: list[dict]
    mode: str
    requirements: list[dict]
    suggestions: list[str]
    architecture: dict
    agreement_samples: list[list[str]]
    agreement_metrics: dict
    validation: dict | None
    events: list[dict]
    revision: int
    clarification_round: int
    clarifications: list[dict]
    confirmed_at: str
    action: str
    payload: dict


def now():
    return datetime.now(timezone.utc).isoformat()


def change(state, stage, message, **fields):
    return {
        **fields,
        "stage": stage,
        "revision": state.get("revision", 0) + 1,
        "events": [*state.get("events", []), {"at": now(), "message": message}],
    }


def assess(requirement, candidate, round_number):
    ambiguous = candidate["ambiguous"]
    needs_answer = ambiguous and round_number < 2 and not candidate.get("assume")
    options = list(dict.fromkeys(candidate.get("options", [])))
    if needs_answer and len(options) < 2:
        options = list(dict.fromkeys([
            *options, "Use the proposed behavior as written.", "Keep this decision open for review.",
        ]))
    return {
        **requirement,
        "key": candidate["key"],
        "text": candidate["text"],
        "category": candidate["category"],
        "status": "needs_clarification" if needs_answer else (
            "assumed" if ambiguous or candidate.get("assume") else "ready"
        ),
        "question": candidate.get("question") or DEFAULT_QUESTION,
        "options": options,
    }


def apply_agreement(requirements, samples):
    reference = [row for row in requirements if row["status"] not in {"client_added", "client_edited"}]
    details = compare(reference, samples)
    matches_by_id = {row_id: [item["reason"] is None for item in readings] for row_id, readings in details.items()}
    for row in reference:
        votes = matches_by_id[row["id"]]
        row["agreement"] = {"matches": sum(votes), "total": len(votes)}
        if sum(votes) / len(votes) < THRESHOLD and row["status"] == "ready":
            row.update(
                status="needs_clarification",
                question=AGREEMENT_QUESTION,
                options=[ASSUME, REMOVE],
            )
    return {
        "samples": len(samples),
        "reference_count": len(reference),
        "single_sample_matches": sum(votes[0] for votes in matches_by_id.values()),
        "consensus_matches": sum(sum(votes) / len(votes) >= THRESHOLD for votes in matches_by_id.values()),
        "readings": samples,
        "comparisons": [
            {"id": row["id"], "text": row["text"], "matches": matches_by_id[row["id"]], "details": details[row["id"]]}
            for row in reference
        ],
    }


def extract(state, provider):
    report_progress("Extracting requirements from the brief locally.")
    agent = provider()
    candidates = agent.assess(state["kind"], state["brief"])
    requirements = [assess({"id": f"R{i}"}, candidate, 0)
                    for i, candidate in enumerate(candidates, 1)]
    samples = state.get("agreement_samples")
    if samples:
        report_progress("Comparing the five interpretations against extracted requirements.")
    metrics = apply_agreement(requirements, samples) if samples else {}
    by_text = {row["text"].rstrip(".").casefold(): row for row in requirements}
    for feature in state.get("accepted_features", []):
        text = feature["requirement"]
        normalized = text.rstrip(".").casefold()
        criterion = f"Acceptance: {feature['acceptance_criterion']}"
        existing = by_text.get(normalized)
        if existing is not None:
            if criterion not in existing["text"].splitlines():
                existing["text"] += f"\n{criterion}"
            continue
        row = {
            "id": f"R{len(requirements) + 1}",
            "text": f"{text}\n{criterion}",
            "status": "client_added",
        }
        by_text[normalized] = row
        requirements.append(row)
    stage = "clarification" if any(r["status"] == "needs_clarification" for r in requirements) else "review"
    return change(
        state, stage, "Requirements extracted locally",
        requirements=requirements, mode="agreement" if samples else "local", clarification_round=0,
        agreement_metrics=metrics,
        suggestions=agent.suggest(state["kind"], state["brief"]),
    )


def answer(state, provider):
    report_progress("Applying your answer to the flagged requirement.")
    submitted = state["payload"]["answer"]
    previous = next(row for row in state["requirements"] if row["status"] == "needs_clarification")
    candidate, = provider().assess(state["kind"], state["brief"], previous, submitted)
    round_number = previous.get("clarification_round", 0) + 1
    answered_at = now()
    if candidate.get("omit"):
        requirements = [row for row in state["requirements"] if row["id"] != previous["id"]]
    else:
        updated = assess(previous, candidate, round_number)
        updated.update(answer=submitted, answered_at=answered_at, clarification_round=round_number)
        if updated["status"] == "ready":
            updated["status"] = "clarified"
        requirements = [updated if row["id"] == previous["id"] else row for row in state["requirements"]]
    stage = "clarification" if any(r["status"] == "needs_clarification" for r in requirements) else "review"
    clarifications = [*state.get("clarifications", []), {
        "id": previous["id"], "question": readable_question(previous["question"]), "answer": submitted, "at": answered_at,
    }]
    return change(
        state, stage, "Clarification answered", requirements=requirements, clarifications=clarifications,
    )


def edited_requirements(state):
    previous = {row["id"]: row for row in state["requirements"]}
    requirements = []
    for edit in state["payload"]["requirements"]:
        original = previous.get(edit["id"])
        if original is None:
            original = {"id": f"R-{uuid4().hex[:12]}", "status": "client_added"}
        elif original["text"] != edit["text"]:
            original = {**original, "status": "client_edited"}
            original.pop("agreement", None)
        requirements.append({**original, "text": edit["text"]})
    return requirements


def check_agreement(state):
    report_progress("Scoring matches and opening any needed clarifications.")
    requirements = edited_requirements(state)
    metrics = apply_agreement(requirements, state["agreement_samples"])
    stage = "clarification" if any(row["status"] == "needs_clarification" for row in requirements) else "review"
    return change(state, stage, "Agreement checked", requirements=requirements, agreement_metrics=metrics, mode="agreement")


def confirm(state):
    report_progress("Saving the confirmed requirements.")
    return change(
        state, "confirmed", "Requirements confirmed",
        requirements=edited_requirements(state), confirmed_at=now(),
    )


def design(state):
    report_progress("Mapping confirmed requirements to tables, routes, and pages.")
    architecture = build_architecture(state["kind"], state["requirements"])
    report_progress("Saving the architecture and its requirement links.")
    return change(state, "designed", "Architecture drafted", architecture=architecture, validation=None)


def validate_architecture(state, sandbox):
    architecture = build_architecture(state["kind"], state["requirements"])
    validation = validate_build(architecture, state["requirements"], sandbox)
    event = {
        "passed": "Sandbox checks passed",
        "failed": "Sandbox checks need human review",
        "no_mapped_tests": "No supported tests mapped to this blueprint",
    }[validation["status"]]
    return change(state, "designed", event, architecture=architecture, validation=validation)


def config(project_id):
    return {"configurable": {"thread_id": project_id}}


def public(state):
    data = {key: value for key, value in state.items() if key not in {"action", "payload", "agreement_samples"}}
    metrics = data.get("agreement_metrics", {})
    comparisons = metrics.get("comparisons", [])
    if comparisons and "details" not in comparisons[0]:
        data["agreement_metrics"] = {**metrics, "comparisons": [
            {**row, "details": [explain_reading(row["text"], reading) for reading in metrics["readings"]]}
            for row in comparisons
        ]}
    if data.get("stage") == "clarification":
        data["requirements"] = [
            {**row, "question": readable_question(row["question"]),
             "options": [ASSUME if option == "Keep the wording and mark it as an assumption." else option
                         for option in row["options"]]}
            if row["status"] == "needs_clarification" else row
            for row in data["requirements"]
        ]
    return data


def create_app(database=Path("srds.sqlite"), provider=LocalRequirements,
               enhancer=enhance_brief, agreement_sampler=sample_agreement, sandbox=run_sandbox):
    catalog_lock = Lock()
    enhancement_slots = BoundedSemaphore(2)
    sandbox_slots = BoundedSemaphore(2)
    project_locks = tuple(Lock() for _ in range(32))

    def project_lock(project_id):
        return project_locks[hash(project_id) % len(project_locks)]

    @asynccontextmanager
    async def lifespan(app):
        database.parent.mkdir(parents=True, exist_ok=True)
        with (
            SqliteSaver.from_conn_string(str(database)) as saver,
            closing(sqlite3.connect(database, check_same_thread=False)) as catalog,
        ):
            catalog.execute(
                "CREATE TABLE IF NOT EXISTS project_catalog "
                "(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, title TEXT NOT NULL, deleted_at TEXT)"
            )
            if "deleted_at" not in {row[1] for row in catalog.execute("PRAGMA table_info(project_catalog)")}:
                catalog.execute("ALTER TABLE project_catalog ADD COLUMN deleted_at TEXT")
            catalog.commit()
            graph = StateGraph(State)
            graph.add_node("extract", lambda state: extract(state, provider))
            graph.add_node("answer", lambda state: answer(state, provider))
            graph.add_node("confirm", confirm)
            graph.add_node("agreement", check_agreement)
            graph.add_node("design", design)
            graph.add_node("validate", lambda state: validate_architecture(state, sandbox))
            actions = ("extract", "answer", "confirm", "agreement", "design", "validate")
            for name in actions:
                graph.add_edge(name, END)
            graph.add_conditional_edges(
                START, lambda state: state["action"],
                {name: name for name in actions},
            )
            app.state.graph = graph.compile(checkpointer=saver)
            app.state.catalog = catalog
            yield

    app = FastAPI(title="SRDS Workspace", lifespan=lifespan)
    app.add_middleware(ProjectStream)

    @app.get("/api/health")
    def health():
        return {"application": "srds-studio", "workspace": os.environ.get("SRDS_LAUNCH_ID", "")}

    @app.get("/api/inference")
    def inference_mode():
        settings = dotenv_values(ENV_FILE, interpolate=False)
        return {"local": selected_provider(settings) == "ollama"}

    def run(data, project_id):
        return app.state.graph.invoke(data, config(project_id))

    def load(project_id):
        with catalog_lock:
            row = app.state.catalog.execute(
                "SELECT deleted_at FROM project_catalog WHERE id = ?", (project_id,)
            ).fetchone()
        if row is None or row[0] is not None:
            raise HTTPException(404, "Project not found")
        state = app.state.graph.get_state(config(project_id)).values
        if not state:
            raise HTTPException(404, "Project not found")
        if state.get("stage") == "review" and "suggestions" not in state:
            return {**state, "suggestions": provider().suggest(state["kind"], state["brief"])}
        return state

    @app.get("/api/projects")
    def projects(deleted: bool = False):
        with catalog_lock:
            rows = app.state.catalog.execute(
                "SELECT id, title FROM project_catalog WHERE (deleted_at IS NOT NULL) = ? "
                "ORDER BY created_at DESC LIMIT 50", (deleted,),
            ).fetchall()
        return [{"id": project_id, "brief": title} for project_id, title in rows]

    @app.get("/api/projects/{project_id}")
    def project(project_id: str):
        return public(load(project_id))

    def set_project_deleted(project_id, deleted):
        with project_lock(project_id), catalog_lock, app.state.catalog:
            changed = app.state.catalog.execute(
                "UPDATE project_catalog SET deleted_at = ? WHERE id = ?",
                (now() if deleted else None, project_id),
            )
            if not changed.rowcount:
                raise HTTPException(404, "Project not found")
        return {"id": project_id, "deleted": deleted}

    @app.post("/api/projects/{project_id}/delete", dependencies=[Depends(validate_mutation)])
    def delete_project(project_id: str):
        return set_project_deleted(project_id, True)

    @app.post("/api/projects/{project_id}/restore", dependencies=[Depends(validate_mutation)])
    def restore_project(project_id: str):
        return set_project_deleted(project_id, False)

    @app.post("/api/projects/enhance", dependencies=[Depends(validate_mutation)])
    def enhance(input: BriefInput) -> Enhancement:
        validate_project_scope(input.kind, input.brief)
        if not enhancement_slots.acquire(blocking=False):
            raise HTTPException(429, "The AI service is busy. Try again shortly.")
        try:
            report_progress("Preparing the brief for enhancement.")
            return enhancer(input.kind, input.brief)
        except GroqError as exc:
            raise HTTPException(exc.status, str(exc)) from None
        finally:
            enhancement_slots.release()

    def get_agreement_samples(kind, brief):
        if not enhancement_slots.acquire(blocking=False):
            raise HTTPException(429, "The AI service is busy. Try again shortly.")
        try:
            report_progress("Requesting five independent interpretations.")
            samples = agreement_sampler(kind, brief)
            if len(samples) != SAMPLE_COUNT:
                raise GroqError(502, "The agreement check did not return five interpretations.")
            return samples
        except GroqError as exc:
            raise HTTPException(exc.status, str(exc)) from None
        finally:
            enhancement_slots.release()

    @app.post("/api/projects", status_code=201, dependencies=[Depends(validate_mutation)])
    def create(brief: Brief):
        validate_project_scope(brief.kind, brief.brief)
        project_id = str(uuid4())
        submission = brief.model_dump(exclude={"agreement_check"})
        if brief.agreement_check:
            submission["agreement_samples"] = get_agreement_samples(brief.kind, brief.brief)
        state = run(
            {**submission, "id": project_id, "action": "extract"}, project_id,
        )
        with catalog_lock, app.state.catalog:
            app.state.catalog.execute(
                "INSERT INTO project_catalog (id, created_at, title) VALUES (?, ?, ?)",
                (project_id, now(), " ".join(brief.brief.split())[:100]),
            )
        return public(state)

    def transition(project_id, action, stages, model):
        with project_lock(project_id):
            state = load(project_id)
            allowed_stages = (stages,) if isinstance(stages, str) else stages
            if state["stage"] not in allowed_stages or state["revision"] != model.revision:
                raise HTTPException(409, "Project changed. Reopen the project and try again.")
            if isinstance(model, Confirmation):
                ids = [row.id for row in model.requirements if row.id]
                known_ids = {row["id"] for row in state["requirements"]}
                if (not 1 <= len(model.requirements) <= 50 or len(ids) != len(set(ids))
                        or not set(ids) <= known_ids):
                    raise HTTPException(422, "Submit between 1 and 50 valid requirements.")
            data = {"action": action, "payload": model.model_dump()}
            if action == "agreement":
                data["agreement_samples"] = get_agreement_samples(state["kind"], state["brief"])
            return public(run(data, project_id))

    @app.post("/api/projects/{project_id}/answer", dependencies=[Depends(validate_mutation)])
    def submit_answer(project_id: str, model: Answer):
        return transition(project_id, "answer", "clarification", model)

    @app.post("/api/projects/{project_id}/confirm", dependencies=[Depends(validate_mutation)])
    def submit_confirmation(project_id: str, model: Confirmation):
        return transition(project_id, "confirm", "review", model)

    @app.post("/api/projects/{project_id}/agreement", dependencies=[Depends(validate_mutation)])
    def submit_agreement(project_id: str, model: Confirmation):
        return transition(project_id, "agreement", "review", model)

    @app.post("/api/projects/{project_id}/design", dependencies=[Depends(validate_mutation)])
    def submit_design(project_id: str, model: DesignRequest):
        return transition(project_id, "design", ("confirmed", "designed"), model)

    @app.post("/api/projects/{project_id}/application", dependencies=[Depends(validate_mutation)])
    def submit_application(project_id: str, model: DesignRequest):
        with project_lock(project_id):
            state = load(project_id)
            if state["stage"] != "designed" or state["revision"] != model.revision:
                raise HTTPException(409, "Open the latest saved architecture before generating the application.")
            report_progress("Checking the confirmed requirements and blueprint.")
            architecture = build_architecture(state["kind"], state["requirements"])
            report_progress("Building the application project.")
            try:
                archive = generate_application(state, architecture)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            report_progress("Application ZIP is ready.")
            return {"filename": f"srds-{state['kind']}-staging.zip", "archive": b64encode(archive).decode("ascii")}

    @app.post("/api/projects/{project_id}/validate", dependencies=[Depends(validate_mutation)])
    def submit_validation(project_id: str, model: DesignRequest):
        if not sandbox_slots.acquire(blocking=False):
            raise HTTPException(429, "Sandbox jobs are busy. Try again shortly.")
        try:
            return transition(project_id, "validate", "designed", model)
        except SandboxError as exc:
            raise HTTPException(503, str(exc)) from None
        finally:
            sandbox_slots.release()

    web_build = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if (web_build / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web_build, html=True), name="workspace")

    return app


ROOT = Path(__file__).resolve().parents[2]
legacy_database = ROOT / "srds.sqlite"
database = Path(os.environ["SRDS_DATABASE"]) if "SRDS_DATABASE" in os.environ else (
    legacy_database if legacy_database.is_file() else ROOT / "data" / "srds.sqlite"
)
app = create_app(database)

