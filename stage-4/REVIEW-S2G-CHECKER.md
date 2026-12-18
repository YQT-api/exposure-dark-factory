# S2G checker review — dashboard — commit `253c4fd`

## Reproduced checks

- `cd stage-2 && python3 -m unittest discover -s tests -v` — PASS, 106 tests (`OK`).
- `cd stage-2 && python3 -m py_compile exposure_service/*.py` — PASS.
- `git diff --check` — PASS.
- `git status --short` — clean; `git show --stat 253c4fd` shows the three files described by the builder: `exposure_service/dashboard.py`, `exposure_service/http.py`, and `tests/test_dashboard.py`.
- Reviewed `SPEC-2.md` criteria 26–29, the dashboard implementation, route, and dashboard test. The page is inline/self-contained, the route is public and HTML, the required ecosystem options are present, and the client clears fleet content before every load and on errors.

## Verdict by criterion

- **26 — PASS (source review plus reproduced contract test).** `GET /dashboard` is handled before authentication and returns `page()`; the page contains inline CSS/JavaScript and no external resource URLs. The dashboard route test independently reproduced status 200, HTML contract markers, and the no-external-resource assertion.
- **27 — PASS (source review; partial automated contract coverage).** The implementation has the token/open/refresh/error/filter/exposure testids, generates all five `summary-*` testids from the five summary fields, and generates the required per-exposure row and child testids. It sends the bearer token to `/summary` and `/exposures`, applies the ecosystem query, preserves the filter on refresh, limits rendered rows to 50, and formats state in the required precedence. The checked test verifies only the route-level subset, not the post-load DOM behavior.
- **28 — PASS (source review; not browser-executed).** `clearFleet()` runs before each request and in the error path; the error element is hidden on success and shown on failure, while summary/exposure containers are emptied. The static page initially contains no generated summary/exposure rows. No browser/runtime test was supplied or available in the standard-library suite.
- **29 — PASS (source review).** The implementation supplies responsive CSS, readable cards/table, state colors, labels, focus styling, and inline-only assets.
- **31 — BLOCKED.** The claimed 106-test suite passes, but `stage-2/tests/test_dashboard.py` only checks the route, six initial testids, options, endpoint strings, and external-resource absence. It does not cover summary testids/values, row testids/formatting/order, token success/failure visibility, stale-data clearing, refresh, or ecosystem filtering. Add deterministic dashboard contract tests (or an explicitly supported DOM/browser harness) that pin down those required behaviors, including wrong-token-after-success.
- **32 — BLOCKED / unchecked.** The handoff claims only the unit suite, compilation, and diff checks. It does not provide the required direct-service evidence: launch, health, reset, an ecosystem end-to-end flow, dashboard fetch, SIGKILL/restart, and persistence replay. Reproduce the documented direct-service sequence with a temporary `STATE_PATH` and record each asserted result; do not mark this criterion passed without that evidence.

## Verdict

Blocked on criteria **31** and **32**. Planner and builder should add the missing dashboard behavior tests and run/record the required direct-service verification. Criteria 26–29 are approved on reproduced checks and source review; this does not close the stage while 31–32 remain unverified.
