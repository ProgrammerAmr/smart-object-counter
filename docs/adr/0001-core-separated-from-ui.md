# ADR-0001: Computer vision core separated from the UI

- Status: accepted (proposed by the architect, confirmed by the owner; enforced by `tests/test_architecture.py` since M8)
- Date: 2026-12-14

## Context
The MVP UI will be Streamlit because it is the fastest way to get an interactive demo. The team may later want FastAPI + a web/Flutter front end.

## Decision
All detection, tracking, counting and export code lives in `src/counter/` and has no UI imports. Streamlit lives in `app/` and only calls the core's public functions.

## Alternatives considered
- Everything in one Streamlit script: fastest to write, but the logic cannot be tested without the UI and cannot be reused.
- Full layered architecture with services, repositories, DI: too heavy for a small MVP.

## Trade-offs and consequences
One extra folder and a few function signatures to design up front. In return, counting logic is unit-testable, and replacing the UI later does not touch CV code.
