# CLAUDE.md: rules for AI agents working on this repo

Project: Smart Object Counter. Upload a traffic video, draw a line, count vehicles crossing it.
The owner is a student who must understand and explain every line. Teach while building.

## Read first
- docs/01-requirements.md (what), docs/02-architecture.md (how), docs/03-milestones.md (order of work), docs/adr/ (why).

## Environment
- Python venv lives OUTSIDE the repo: /home/amor/venvs/smart-counter. Always use /home/amor/venvs/smart-counter/bin/python and its pip. Never create a venv inside the repo.
- Target machine is CPU-only. Do not add GPU-only code paths.
- Every new dependency: add it pinned to requirements.txt and justify it in the PR (is it really needed?).

## Working rules
1. One milestone at a time (docs/03-milestones.md). Do not start the next one.
2. Before coding, state a short plan and wait for approval.
3. Small commits on a branch `mN-short-name`; never commit to main directly.
4. Every module gets tests (pytest). Counting logic must be pure Python and tested without video or models.
5. The core package (`src/counter/`) must NEVER import streamlit, fastapi, or any UI/web code. `app/` (Streamlit) and `api/` (FastAPI, v2) import the core, never the other way round.
   Flutter (`flutter_app/`, v2) talks to Python only through the HTTP API (docs/02). No CV or counting logic in `app/`, `api/` or `flutter_app/` (ADR-0011).
6. Keep it simple. No databases, cloud, Docker or async unless a milestone asks for it.
7. After finishing, explain each new module: responsibility, inputs/outputs, how it talks to other modules, key library calls, design decisions, alternatives, how to test it.
8. Be honest in reports: separate "implemented", "tested (with output)", and "planned". Never claim something works without running it.
9. Any important decision (library, algorithm, structure) gets an ADR in docs/adr/ using docs/adr/0000-template.md.
10. Do not copy-paste large unexplained code. Prefer readable code over clever code.
