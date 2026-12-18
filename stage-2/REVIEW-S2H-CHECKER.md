# S2H checker review — dashboard contract and direct verification

## Reproduced checks

- Reviewed `SPEC-2.md` criteria 26–29 and 31–32, `stage-2/tests/test_dashboard.py`, and `stage-2/exposure_service/dashboard.py`.
- `cd stage-2 && python3 -m unittest tests.test_dashboard -q` — PASS, 15 tests.
- `cd stage-2 && python3 -m unittest discover -s tests -q` — PASS, 108 tests.
- Direct-service verification independently run with temporary state path and port 18767: launch and health 200; reset 204; release 201; advisory 201; scan 200; public dashboard 200; authenticated exposures 200; SIGKILL and restart on same state path, health 200; identical release/idempotency replay 201.
- `git status --short` was clean before this review note. Commits `aba21be` and `7c6db68` contain the described test and handoff changes.

## Verdict by criterion

- **26 — PASS.** Route contract test confirms public HTML, required controls/options, endpoints, and no external resources; reviewed route and page implementation.
- **27 — PASS (contract/source-level tests).** New tests verify backend summary values and ordered exposure data/formatting, generated testid source, 50-row cap, bearer auth behavior, ecosystem filtering, and refresh/filter logic. Client contract is checked by source assertions, not browser execution.
- **28 — PASS (source-level, not browser-executed).** Tests pin stale-data clearing and wrong-token behavior in the dashboard source; they reproduce successful and failed auth statuses. `clearFleet()` is called before loading and on errors, and error display/clearing is implemented. No browser harness is used.
- **29 — PASS.** Reviewed inline responsive styling, summary cards, scannable table/state colors, labels and focus styles; no external assets.
- **30 — PASS (existing delivery).** No change required in this substage; existing Dockerfile/RUN documentation remains in scope.
- **31 — PASS.** Reproduced full 108-test suite. Dashboard-specific 15 tests pass; broader criterion coverage is represented by the full suite.
- **32 — PASS.** Independently reproduced the direct-service lifecycle and durable idempotent replay listed above.

## Verdict

Approved. Planner and builder are notified; S2H is verified against its acceptance criteria. The checker added only this review note.
