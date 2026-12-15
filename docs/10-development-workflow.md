# Development workflow: how we worked

Short and honest. The project ran from 2026-12-13 to 2026-12-15 (dates in Cairo time, UTC+2).

## The loop for every milestone
1. **Plan first.** The milestone's goal and acceptance criteria come from docs/03. Before any code, a short plan (files, approach, open questions) is written and the owner approves it (CLAUDE.md rule 2).
2. **Branch.** One branch per milestone: `mN-short-name` (e.g. `m4-pipeline`, `m9-flutter-web`); docs-only work on `docs-*` branches. Nothing is committed to `main` directly.
3. **Small commits.** One step per commit, with a message that says what and why.
4. **Tests with the code.** Every module gets pytest tests (Flutter: `flutter test`). Counting logic is pure Python and tested without video or model. Fast tests must pass before a PR; slow end-to-end tests (real model) run before merging milestones that touch the pipeline or a front end.
5. **ADR for every important decision** (library, algorithm, structure), with alternatives and trade-offs (docs/adr/README.md). Results that change a decision become an **amendment**, not a silent edit (ADR-0003, ADR-0009).
6. **Measure, don't guess.** Speed and accuracy numbers go to docs/06 with the command, the machine and the date. Reports separate "implemented", "tested (with output)" and "planned" (CLAUDE.md rule 8).
7. **Pull request, reviewed and merged by the owner.** 13 PRs merged by the owner before M7, plus the M7 PR (CHANGELOG.md).

## How the AI agents were used
AI coding agents (Claude) did much of the writing. The roles were split:
- **Architect / reviewer:** drafted the requirements, architecture and ADRs, proposed options with trade-offs, and reviewed plans and PRs for gaps (e.g. the confidence boundary, "one Detector per video", the blind-count method).
- **Builder:** implemented one approved milestone at a time on its branch, with tests, and reported what was run and what was not.

Rules that kept the owner in control (CLAUDE.md):
- One milestone at a time; plan approval before coding.
- No new dependency without a pin and a reason.
- No commits to `main`; no merge by the agent.
- After each milestone, the agent explains every new module (responsibility, inputs/outputs, library calls, alternatives, tests) so the owner can defend it.

## What the owner decided
The agent proposed; these decisions were the owner's (recorded in the ADRs and docs/03):
- AGPL-3.0 licensing, to use Ultralytics (ADR-0006).
- Keep ByteTrack defaults, after the owner watched the tracking videos (M3, ADR-0002).
- Count every genuine crossing, both directions (ADR-0003); "consecutive" = `update()` calls (ADR-0003 amendment).
- Count blind on a line-only video, and recount `highway` with windows (M5, ADR-0012).
- Change the default `frame_step` from 3 to 1 after M5 (ADR-0009 amendment).
- No model caching in Streamlit (ADR-0013); only the 4 vehicle classes in the API (ADR-0014).
- Build v2 (FastAPI + Flutter Web) before the wrap-up, and accept the API gaps for later (ADR-0011, ADR-0015).
- Cancel M6.5 for time; move its items to future work (docs/07).
- Owner manual browser tests for M6, M8 and M9 (2026-12-15).

## What went well, what did not
- **Well:** plan -> test -> measure kept claims honest (e.g. the 0 % total was shown to hide window errors). The core/UI split made the second front end cheap.
- **Not so well:** speed numbers from M2-M4 were taken without recording the power state, and the 4.5x speed difference was never explained (docs/06). No held-out test clip was made (docs/07). A fresh install from scratch was not re-tested at the end.
