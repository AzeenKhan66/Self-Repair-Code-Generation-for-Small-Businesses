# Project Agent Guidelines

## Source of Truth

1. Read `.groot/decisions.md` for the project architecture and approved decisions.
2. Read `DESIGN.md` for UI tokens and guardrails.
3. Read the relevant documents in `.groot/specs/<feature>/` before editing code.
4. Follow Accepted ADRs and approved spec contracts. Get explicit user approval to change either.
5. Record new architectural and library decisions as `ADR-NNN` entries in `.groot/decisions.md`.

## Project Constraints

The product scope is booking and inventory CRUD applications. Keep the platform database separate from generated application databases. Generated code must execute only in the isolated sandbox defined by the SRDS. Write and run tests against each increment's acceptance criteria before marking it complete.
