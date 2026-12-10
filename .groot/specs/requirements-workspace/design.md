# Design — Requirements workspace

React presents the intake, clarification and review views. FastAPI validates HTTP input. LangGraph routes processing and persists snapshots in SQLite. The Requirements Agent uses local sentence and clause rules to extract and classify requirements, then flags vague language for clarification. This milestone uses a local single-user workspace.

```mermaid
flowchart LR
  Client --> React --> FastAPI --> LangGraph --> SQLite
  LangGraph --> RequirementsAgent
```

The API exposes a project collection, persisted project snapshots, and stage-specific answer and confirmation commands. Pending questions have stable requirement IDs. The API rejects stale revisions with HTTP 409. The graph stores dated events with each transition. Errors preserve user form input. Timestamped confirmation ends the slice.

Verify both project types, invalid input, stale revisions, reopening a saved project, and keyboard-accessible clarification and review.
