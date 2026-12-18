# PLAN-S3-3B — criteria 13–28, serialized small substages

Planner plan of 2026-12-16 ~20:15 CST. Status at plan time: criteria 1–12
Checker-approved (REVIEW-S3-3A-FIX-CHECKER.md). HEAD c494773. Uncommitted:
store.py history foundation, mutations.py snapshot +3, new
tests/test_s3_3b1_history.py (12 tests, pass), test_s2b_ecosystem_flow.py
import tweak, seat_runner.py relay3 harness change. Full suite 129 OK.

Rules for every substage: one Builder turn, well under 25 tool steps
(grep instead of re-reading whole files/logs; no full re-read of SPEC-3.md);
focused tests + full suite (`cd stage-3 && python3 -m unittest discover -s
tests -q`) must pass before commit; commit every substage; never touch
stage-1/ or stage-2/; Builder never declares a stage passed — Checker does.

## S3-3B1-FIN (immediate) — commit verified foundation work
Two commits: (a) harness: seat_runner.py relay3 emergency-relay support only;
(b) stage-3: store.py, mutations.py, tests/test_s3_3b1_history.py,
tests/test_s2b_ecosystem_flow.py. Plus HANDOFF-S3-3B1-BUILDER.md evidence.
Criteria touched: durable-history foundation for 14; lower-bound groundwork
for 21/22. Does NOT close any criterion by itself.

## S3-3B2 — criterion 13
`as_of` param on GET /exposures and GET /summary; integer 0..max accepted
day; anything else 422 validation_failed, checked after `limit` and `after`.

## S3-3B3 — criteria 14+15
Reconstruct end-of-day fleet from history across restarts and
export/import; as_of exposures with then-current version/via, exploited
(exploited_day <= as_of), overdue (as_of > fix_by).

## S3-3B4 — criteria 16+17
as_of summary (day=as_of, counts/risk from that day's exposures, SPEC.md
§11 weights); all other /exposures query params (filters, ecosystem,
pagination, cursors) apply identically with as_of.

## S3-3B5 — criterion 18
GET /deployments/{id} accepts as_of, same validation; shows then-criticality/
windows, latest scan up to that day, last_scan_day (null if none); not-yet-
created deployment behaves as not-found does without as_of.

## S3-3C1 — criteria 19+20
POST /_test/import accepts stage-2 exports; releases require nothing;
ecosystems kept; quarter continues; pre-export completed responses replay
exactly (idempotent across stage-2 import).

## S3-3C2 — criteria 21+22
as_of lower bound = highest recorded day of import; earlier refused 422;
bound survives restart and stage-3 export/import round-trip; round-trip
carries requires, history, bound.

## S3-3D1 — criteria 23+24
Starting policy: upgrade added only when rule 3 allows it into the plan;
version = oldest rule-3-allowed version closing the exposure; pass over
unclosable exposures; walk-again on add; else first exposure closable by a
rule-3-allowed set, fewest upgrades; stop when none.

## S3-3D2 — criterion 25
Deterministic bounded set search (fewest first, existing plan ordering as
tie-break), no unbounded subsets, within 1s/request on plausible fleets.

## S3-3E1 — criteria 26+27
Dockerfile + RUN.md updated per SPEC-2 c30 for Stage 3; test-coverage audit
against every numbered criterion incl. carried Stage 1+2 suites; full suite
passes.

## S3-3E2 — criterion 28 + final summary
Live verification (no Docker): launch, health, reset, requires/via flow,
as_of read, dashboard fetch, SIGKILL/restart persistence incl. history;
evidence in handoff; final Stage 3 summary ends NEXT: human. No Stage 4.

## Planner decisions (human may overturn)
- D1: seat_runner.py relay3 change is committed as its own harness commit
  (SETUP-NOTES 19:44 records user-approved Fortytwo switch; needed for a
  clean tree).
- D2: S3-3B1 foundation closes no criterion; 13–18 stay open until the
  as_of endpoints land.
- D3: strict serialization 13→18, 19→22, 23→25, 26→28; one substage per
  Builder turn; final NEXT: human only when 1–28 Checker-approved,
  committed, tree clean.
## S3-3B2 dispatch record (2026-12-16)

S3-3B1-FIN closed on Checker approval (`7f79620`,
REVIEW-S3-3B1-FIN-CHECKER.md). S3-3B2 dispatched to Builder.

- D4: interim behavior — a valid `as_of` returns the current-day view;
  per D2 criteria 14–17 stay open until S3-3B3/B4 land reconstruction.
- D5: GET /summary gains only `as_of` parsing/validation in S3-3B2; no new
  unknown-parameter rejection (criterion 13 does not require it).
- D6: leading-zero `as_of` (e.g. `007`) is accepted as the parsed integer,
  consistent with existing `limit` handling (`[0-9]+` then `int()`); pinned
  by a test. Human may overturn any of D4–D6.

## S3-3B2 close record + S3-3B3 dispatch record (2026-12-16)

S3-3B2 closed on Checker approval (code `8435408`, review
REVIEW-S3-3B2-CHECKER.md, review commit `09789a9`; Checker reproduced the
focused 18-test suite, the full 147-test suite, and clean scope/whitespace;
Planner re-ran the focused suite at HEAD before dispatching: 18 OK, tree
clean). Criterion 13 closed in interim form per D4–D6. Criteria 14–18 stay
open per D2. The handoff's pre-edit 129-test baseline claim stands noted as
unverified-only, not gating (Checker note). S3-3B3 dispatched to Builder.

## S3-3B3 scope (criteria 14+15)

End-of-day reconstruction for GET /exposures?as_of from durable history
(criterion 14, incl. across restarts and export/import) and then-current
exposure fields (criterion 15). /summary content untouched this stage
(criterion 16 lands in S3-3B4); only the D7(d) validation refusal applies
there too.

Files Builder may touch: stage-3/exposure_service/**, stage-3/tests/**,
stage-3/HANDOFF-S3-3B3-BUILDER.md (new). stage-1/ and stage-2/ remain
off-limits, as does PLAN-S3-3B.md. store.py/mutations.py are approved
foundation: changes need justification in the handoff. Required checks:
focused new suite OK, then full suite (`cd stage-3 && python3 -m unittest
discover -s tests -q`) OK, commit, tree clean.

## Planner decisions on S3-3B3 (human may overturn)
- D7: end-of-day(as_of) boundary. (a) as_of == state["day"] → current state.
  (b) else the latest history snapshot with day ≤ as_of. (c) if none exists
  and history_floor == 0 → the initial_state(config) view: no accepted
  request occurred at or below as_of, so the day-0 fleet is exact, and this
  keeps criterion 13's pinned [0, day] acceptance on live services. (d)
  as_of < history_floor with floor > 0 (import-derived) → 422
  validation_failed on both read routes: pre-grounds criterion 21's "refuse,
  not approximate"; formal criterion-21 closure stays S3-3C2. Exposure
  output carries no token material, so (c) is observationally exact even
  after token rotation.
- D8: criterion 15's exploited/overdue are evaluated against as_of, not the
  reconstructed snapshot's day (they differ when no request landed between
  the last snapshot ≤ as_of and as_of). The existing exposure_object
  computes from state["day"]; Builder must parameterize it and pin the
  between-days case with a test.

## S3-3B3 close + S3-3B4 dispatch (criteria 14+15 approved)

Closed S3-3B3 on Checker approval in `REVIEW-S3-3B3-CHECKER.md`: Checker
independently ran the focused suite (28 tests) and full suite (202 tests),
both passed. Criterion 14 and 15 are approved. No implementation changes
were part of the coverage follow-up.

S3-3B4 — criteria 16+17 — dispatched to Builder. Implement historical
`as_of` summary content (`day=as_of`, counts/risk derived from that day's
exposures and SPEC.md §11 weights) and ensure every other GET /exposures
query parameter (filters, ecosystem, pagination, cursors) applies identically
with `as_of`. Do not alter criterion 18 deployment history behavior or
criteria 19+ onward. Preserve existing 422 validation behavior and ordering.

Files Builder may touch: `stage-3/exposure_service/**`, `stage-3/tests/**`,
and new `stage-3/HANDOFF-S3-3B4-BUILDER.md`. Do not touch stage-1/, stage-2/,
or this plan. Required check: focused new/affected tests pass, then
`cd stage-3 && python3 -m unittest discover -s tests -q` passes; commit the
stage and leave a clean tree. Checker verifies criteria 16 and 17 with tests
and evidence before Planner closes the stage.

## S3-3B4 conflict resolution (Planner decision D9)
The inherited `test_summary_accepts_as_of_within_day` assertions are the
S3-3B2 interim contract (valid `as_of` equals the current summary) and are
superseded by S3-3B4 criteria 16+17. The required behavior is historical
summary content: `day=as_of`, with counts and risk calculated from the
reconstructed as-of view. Builder may update that stale test (and any other
B3-era summary expectation) to assert the S3-3B4 contract; this is a test
maintenance change, not a relaxation of the stage. Do not change the S3-3B4
criterion or revert the implementation to current-day behavior. The focused
and full suites must both pass after the test update. Human may overturn D9.

## S3-3B4 close record + S3-3B5 dispatch (2026-12-16)

S3-3B4 is closed on Checker approval recorded in commit `7f226d7`,
`REVIEW-S3-3B4-CHECKER.md`: criteria 16 and 17 approved; focused suite
passed (26 tests); full suite passed in background (228 tests, exit 0);
tree was clean. Commit `7f226d7` contains only the Checker-owned review
update, so no Builder recovery or restoration is required. Criteria 16 and
17 are now closed. No Stage 4 is planned.

### S3-3B5 — criterion 18 — dispatched to Builder

**Builder, implement criterion 18 only.** Exact requirement from
`stage-3/SPEC-3.md`:

> 18. `GET /deployments/{deployment_id}` accepts `as_of` too, same validation
> rule, and shows the deployment as it stood at the end of that day: the
> criticality and windows it had then, what its latest scan up to that
> day reported, and that scan's `day` as `last_scan_day` (`null` when there
> was none). A deployment not yet created by `as_of` behaves as not-found does
> without `as_of` (same status/body shape).

Owned files: `stage-3/exposure_service/**`, `stage-3/tests/**`, and new
`stage-3/HANDOFF-S3-3B5-BUILDER.md`. Do not touch `stage-1/`, `stage-2/`,
or this plan. Do not implement criteria 19+.

Acceptance checks: add or update focused tests proving `as_of` uses the
same validation behavior as the other historical reads, returns the
historical criticality/windows, selects the latest scan at or before the
requested day and reports its day (including `null` with no scan), and
returns the ordinary not-found status/body shape for a deployment created
only after `as_of`. Run the focused criterion-18 test suite and then the
full suite. The full-suite command is:
`cd stage-3 && python3 -m unittest discover -s tests -q`.
If the full suite exceeds the tool timeout, run it in the background with
stdout/stderr captured, poll to completion, record the exit status and test
count, then remove temporary capture files. Commit the implementation,
tests, and handoff; leave the tree clean. The handoff must list files,
commands, and actual results. Builder must not declare approval: after
commit and evidence, finish the handoff message with exactly `NEXT: checker`.
