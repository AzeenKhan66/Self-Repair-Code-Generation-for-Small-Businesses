# Architecture & Design Decisions

This record traces the 30% milestone to the supplied SRDS, especially Sections 1.3, 3.1, 3.2, 3.3.3, and 5.6.

## ADR-001 — Deliver a requirements workspace as the first milestone

- **Status** — Accepted
- **Date** — 2026-12-10
- **Context** — The first delivery needs a working UI and a demonstrable part of the project's research contribution. The SRDS describes client intake, consistency-based clarification, and confirmation before the architecture and generation stages.
- **Options considered**
  1. Deliver intake through confirmation for Booking and Inventory. Demonstrates the early human-in-the-loop flow and exercises the UI, API, workflow, and persistence together.
  2. Deliver a UI prototype covering all eight modules. Shows the full navigation concept but provides little evidence of a working requirements pipeline.
- **Recommendation** — Choose option 1. Treat 30% as a milestone boundary, with partial delivery of M1, M2, and M4. A client can submit a brief, inspect agreement scores, respond to low-confidence questions, edit the requirements, confirm the final list, and reopen the saved project.
- **Consequences** — Confirmation records the handoff to design. Architect output, generated code, sandbox execution, repair, bundling, and evaluation belong to later increments. The UI makes the boundary visible.

## ADR-002 — Follow the SRDS stack with live inference

- **Status** — Superseded by ADR-003
- **Date** — 2026-12-10
- **Context** — The requirements flow needs schema validation, durable human checkpoints, and a repeatable demonstration. The SRDS specifies Gemini for live inference and permits recorded responses for reproducible testing.
- **Decision** — Use React with Vite, FastAPI and Pydantic, LangGraph's SQLite checkpoint store, and the Gemini API. The production application requires real provider responses. Automated tests may inject controlled data through the provider boundary. Keep PostgreSQL for future generated applications, per the SRDS.
- **Consequences** — Workflow inference requires server credentials and provider availability. Failure must be visible and preserve input for retry. The first milestone is a single-user local workspace. SQLAlchemy-backed domain tables, authentication, and the downstream agents are follow-up work.

### Implementation references

- [FastAPI full-stack template API routing](https://github.com/fastapi/full-stack-fastapi-template/blob/master/backend/app/api/main.py) shows feature routers composed at the application boundary.
- [FastAPI full-stack template frontend shell](https://github.com/fastapi/full-stack-fastapi-template/blob/master/frontend/src/routes/_layout.tsx) shows a shared navigation layout and route guard.
- [LangGraph interrupt implementation](https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/langgraph/types.py) documents checkpoint-backed pauses and node replay on resume.

## ADR-003 — Run requirements extraction offline

- **Status** — Accepted
- **Date** — 2026-12-10
- **Decision** — Process the user's text with a local extraction, classification, and ambiguity agent. Store edits and confirmations using the existing SQLite workflow.
- **Consequences** — Running the milestone requires zero external credentials. This replaces the SRDS provider-based sampling design with rule-based ambiguity detection. Project reviews show requirement status and omit agreement percentages.

## ADR-004 — Extend the first milestone through architecture

- **Status** — Accepted
- **Date** — 2026-12-10
- **Decision** — Extend the local workspace from intake through generation of a traceable architecture blueprint for confirmed Booking and Inventory requirements. Map supported CRUD requirements through local domain rules and list requirements that need further design decisions.
- **Consequences** — The blueprint is stored with the project and downloadable as JSON. Application generation and repair remain downstream increments.

## ADR-005 — Make Groq enhancement opt-in

- **Status** — Accepted
- **Date** — 2026-12-10
- **Decision** — Call Groq only when the user requests enhancement. Return a rewrite, questions, and suggestions with acceptance criteria. The user controls which text and features enter the local requirements flow.
- **Consequences** — The enhancement sends the brief and app type to Groq and requires a server-side key. Local extraction and architecture can run without the key.

## ADR-006 — Use local inference as backup

- **Status** — Accepted
- **Date** — 2026-12-11
- **Decision** — Opt-in enhancement and agreement checks use Groq first and retry through loopback Ollama after a provider failure. A fallback agreement check uses five samples from the local model so the count represents one provider.

## ADR-007 — Package the workspace for local handoff

- **Status** — Accepted
- **Date** — 2026-12-11
- **Decision** — Separate backend, frontend, docs, tests, and release scripts. Ship a Windows x64 portable build with its own Python runtime and prebuilt frontend. Keep model runtimes and Docker optional.
- **Consequences** — A new workspace uses `data/srds.sqlite`. Existing source installations continue to read their root database. Deleting a project moves it to a recoverable Trash list.
