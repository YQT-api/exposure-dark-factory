# 4D1 builder handoff

Resumed the 11 in-progress Stage 4 files from `18903cc` with an empty index. The focused check did not expose a failure, so no implementation or test edits were needed on resume. Scope is SPEC-4 criteria 12–14; accepted-risk planner behavior remains for 4D2.

## Evidence for checker

- **12 — Endpoint, check order, and replay.** `http.py` routes `POST /acceptances` to ops and teams, validates the exact body and day range, then uses the shared mutation flow for caller-scoped replay/reuse and stale time. The accepted path checks deployment visibility before checking for an open pair and commits `201` with `from: day`. `test_exact_body_and_key_validation_do_not_write`, `test_freeze_order_refusals_scoping_and_rotation`, and `test_pair_is_saved_atomically_with_moment_and_replay` cover token/permission before validation, body validation before reuse or a deployment 404, reuse and replay before stale time, stale time before required state, hidden/missing deployment versus unknown/closed advisory, and byte-identical successful and refused retries after token rotation. The same key is used independently by two teams and ops. The atomicity test exercises a failed disk replacement and checks interval, moment, snapshot, and replay data on successful replacement. `RUN.md` documents the order.
- **13 — Inclusive maximum in the selected view.** `exposures.py` takes the largest `until` satisfying `from <= day <= until` for the selected pair, defaulting to `null`. `test_inclusive_overlaps_exact_summary_and_dashboard_states` covers current, `as_of`, and `as_of` with `known`: the day-13 interval ending at 14 cannot replace the day-12 interval ending at 18; day 18 is covered and day 19 is not. The assertions also cover the inclusive start, pair isolation, filters, and pagination. `test_late_scan_admission_image_reopen_restart_and_transfer` checks the same effective day under different knowledge cutoffs, and that an interval survives a late-scan closure/reopening, restart, and export/import. The remaining persistence tests exercise pre-acceptance format-2 data, a genuine Stage 3 import, and malformed interval/moment imports.
- **14 — Risk and overdue suppression without count or dashboard changes.** `reads.py` counts open and exploited-open exposures before excluding accepted pairs from overdue and risk. The overlap test asserts four open and two exploited-open in both cases: on day 13 the two accepted rows leave `overdue=2`, `risk=9900`; on day 19 after expiration, `overdue=4`, `risk=34650`. It checks the exact exposure rows and existing dashboard state binding (`exploited` takes precedence; accepted unexploited rows have `overdue=false` and show `open`). No dashboard code was changed.

## Checks

Run from `stage-4/`, in this order:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_d1_acceptances -q
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q
```

Focused check (exit `0`):

```text
----------------------------------------------------------------------
Ran 8 tests in 4.827s

OK
```

Full discovery (exit `0`, 389 tests): the shell tool reported `command timed out after 120s`; Python PID `35634` was still running. Polled that same process, captured its stderr, and observed exit `0` via its process status. Discovery was not rerun.

```text
----------------------------------------------------------------------
Ran 389 tests in 189.623s

OK
```

`git diff --check -- stage-4` from the repo root exited `0` with no output before the handoff was added.

## Files in this stage

Paths relative to `stage-4/`:

- `RUN.md`
- `exposure_service/exposures.py`, `exposure_service/http.py`, `exposure_service/reads.py`, `exposure_service/store.py`
- `tests/test_s1c_exposures.py`, `tests/test_s2d_yanks.py`, `tests/test_s4_c2a_moments.py`, `tests/test_s4_c2b2_late_scans.py`, `tests/test_s4_c3_known_reads.py`, `tests/test_s4_d1_acceptances.py`
- `HANDOFF-S4D1-BUILDER.md`
