# Requirements — Requirements workspace

SRDS references: FR-UI-02/03, FR-OR-01/05, FR-RQ-01 through FR-RQ-06. This local milestone covers the client workflow through confirmation.

## Glossary

- **Workspace** — The SRDS browser application and its API.
- **Ambiguity** — Wording the local agent flags for client clarification.

## Acceptance criteria

1.1. WHEN a client submits a Booking or Inventory brief containing 1–5,000 characters, THE Workspace SHALL save a project and identify ambiguous requirements.
1.2. IF the brief is invalid, THEN THE Workspace SHALL display a validation error and retain the input.
2.1. WHEN a requirement is ambiguous, THE Workspace SHALL request clarification with options and a free-text answer.
2.2. WHEN an answer is recorded, THE Workspace SHALL update the affected requirement and retain the answer and timestamp.
3.1. WHILE all pending clarifications are resolved, THE Workspace SHALL allow the client to edit, add, and remove requirements before confirmation.
3.2. WHEN a nonempty list is confirmed, THE Workspace SHALL persist the final list and confirmation timestamp.
3.3. WHILE the project is in review, THE Workspace SHALL show relevant local suggestions separately and include a suggestion in the draft only after the client adds it.
4.1. WHEN a client reopens a project, THE Workspace SHALL restore its persisted stage, requirements, and activity.
4.2. WHEN a client submits a brief or clarification, THE Workspace SHALL extract and classify requirements locally without external APIs or credentials.
5.1. WHILE an optional agreement check is running, THE Workspace SHALL display the extracted requirements from each completed reading as it arrives.
5.2. WHEN an agreement check completes, THE Workspace SHALL show and retain the result of each reading against each compared requirement.
5.3. WHEN a client inspects a reading's comparison, THE Workspace SHALL show the original requirement alongside the closest comparable reading text and explain any mismatch using the comparison rules.
