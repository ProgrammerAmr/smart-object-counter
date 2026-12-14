# ADR-0006: License the project under AGPL-3.0 to use Ultralytics YOLO

- Status: accepted (owner decision, 2026-12-15). Re-review before any deployment or change in how the app is distributed.
- Date: 2026-12-15

## Context
ADR-0002 picked Ultralytics YOLO + ByteTrack and left licensing open, blocking M2. Ultralytics states that using its code or YOLO models (trained weights included) requires either making the whole project available under AGPL-3.0 or obtaining an Enterprise License. AGPL-3.0 Section 13 adds a duty when a modified version is offered to users over a network: those users must be offered its source code.

This ADR summarizes Ultralytics' published terms (https://www.ultralytics.com/license) and the AGPL-3.0 text. It is not legal advice.

## Decision
- Comply with AGPL-3.0: the whole repository is licensed **AGPL-3.0-only**.
- The official, unmodified license text is in `LICENSE` at the repo root (from https://www.gnu.org/licenses/agpl-3.0.txt).
- `pyproject.toml` declares `license = "AGPL-3.0-only"` (SPDX expression, PEP 639; needs setuptools >= 77).
- The source stays publicly available in the GitHub repository.
- M2 (Ultralytics integration) is unblocked.

## Alternatives considered
- Ultralytics Enterprise License: allows closed-source use, but costs money and is not needed for an open portfolio project.
- Apache-2.0 detector (e.g. RF-DETR N/S/M/L): permissive license, but heavier on our CPU-only machine and less documented tracking integration. It stays the fallback; ADR-0004 keeps such a swap inside `detector.py`.

## Trade-offs and consequences
- Anyone may use, change and redistribute this project, under AGPL-3.0 terms. Our own counting code is AGPL too, not MIT/Apache.
- Any hosted version (for example a Streamlit demo, M6 or later) must offer its users the corresponding source. Plan: a visible "Source code" link in the UI pointing to the exact public repo. Review this ADR before deploying.
- Freelance/client work: a client who wants to reuse this code together with YOLO in a closed product needs to accept AGPL-3.0 or buy their own Enterprise License. If that is a blocker, the Apache-2.0 detector fallback applies.
- Third-party code or assets added later must be AGPL-compatible; check the license of every new dependency and sample video.
- Ultralytics may change its terms; re-check the license page when the Ultralytics version is pinned in M2 and before any release.
