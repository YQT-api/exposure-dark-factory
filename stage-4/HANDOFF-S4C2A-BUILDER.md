# Stage 4C2a builder handoff

Dispatch: `c69414e`; approved 4C1 base: `2fefff2`. This records the builder's
changes and evidence for independent Checker review.

Implementation: `ef40801` — `feat(stage-4): persist mutation moments and legacy import floors`.
Handoff commit: `docs(stage-4): record 4C2a builder handoff`.

## Changes and review evidence

1. **Moment data.** `store.py` adds a reset or import baseline with the inherited
   snapshot count; `mutations.py` appends a compact moment for each successful
   timed request. The focused tests check endpoint-generated releases, a scan,
   publication, a same-day amendment, a backdated flag, and a plan. The flag's
   moment is at request day 5, and its stored request still has `since: 3`.
   The storage fixture imports and reopens acceptance order 2, 4, 3, checks
   effective order 2, 3, 4, and checks that a day-3 cutoff stops before the
   day-4 request instead of including the later-accepted scan.
2. **Atomic persistence and retries.** A single `Store.replace` publishes the
   domain changes, accepted day, cached response, moment and snapshot. The
   focused tests compare the export and state file for replay, reuse conflict
   and invalid input. A day-9 unknown-release refusal at high-water day 2 adds
   only its idempotency record. After the missing release is added, its original
   409 status and body still replay byte for byte after reopen and transfer.
   A fresh scan on day 3 with the service at day 4 still gets `409 stale_time`.
3. **Format and floors.** The tests launch the frozen Stage 3 service and
   import its reset and advisory-free day-4 exports. Format 1 identifies both
   as legacy; both floors are the imported day, with no request moments. A
   synthetic pre-marker Stage 4 export with an amendment also gets legacy
   floors and retains its amendment and replay. Native format 2 reset and
   advisory-free positive-day documents transfer with zero floors. The legacy
   current advisory read supplies null amendment and withdrawal days; the
   imported snapshots and idempotency records retain their stored content.
4. **History and transfer.** Populated Stage 3 current and day-3 `as_of`
   exposures, summary and deployment responses agree before and after import
   at day 6. The test advances to day 8, reopens, and transfers through a
   Stage 4 export/reset/import; it checks day-3 reads, the day-6 floors, the
   inherited snapshot prefix, and exact response status and bytes. A native
   fixture checks the complete export (including baseline and moment order),
   current and historical read bytes, and every success retry after reopen
   and transfer. Existing Stage 3 history regressions check the inherited
   `as_of` lower bound and reopening pre-foundation files.
5. **Import validation.** Focused cases reject unknown format, missing baseline,
   malformed history, boolean, future and mismatched floors, an invalid baseline
   split, wrong moment days and positions, a broken replay reference and missing
   moments. Each yields `422 validation_failed`; the raw export response and
   state-file bytes remain unchanged after every rejection. The dispatch run
   also covers the unchanged genuine Stage 3 publication/flag replay regression
   and 4C1 backdated flag and severity deadline regressions.
6. **Verification and scope.** The implementation commit's paths were checked
   against the dispatch allowlist; Stage 4 was clean after that commit. The
   tracked implementation is `exposure_service/store.py`,
   `exposure_service/mutations.py`, `tests/test_s4_c2a_moments.py`, and `RUN.md`
   under `stage-4/`. The remaining implementation paths contain fixture setup
   changes only: `tests/test_s1e_state_transfer.py`, `tests/test_s3_3b1_history.py`,
   `tests/test_s3_3b3_asof_history.py`, `tests/test_s3_3b5_deployment_asof.py`,
   `tests/test_s3_3c2_roundtrip.py`, and `tests/s3_3d2_audit.py`. They supply
   legacy images for synthetic fixtures and preserve the inherited assertions.

## Verification from `stage-4`

```sh
python3 -m unittest tests.test_s4_c2a_moments -q
python3 -m unittest tests.test_s1e_state_transfer tests.test_s3_3b1_history \
  tests.test_s3_3b3_asof_history tests.test_s3_3b5_deployment_asof \
  tests.test_s3_3c1_import tests.test_s3_3c2_roundtrip \
  tests.test_s4_b1_advisories tests.test_s4_c1_deadlines_history -q
python3 -m unittest discover -s tests -q
```

These ran in order. The full suite was launched once; its separately captured
exit file was read after completion.

```text
Focused: Ran 8 tests in 4.631s — OK (exit 0)
Dispatch regressions: Ran 128 tests in 64.787s — OK (exit 0)
Full suite: Ran 358 tests in 178.021s — OK (exit 0)
```

An extra fixture smoke check constructed and validated all three planner audit
fixtures (`ordinary`, `stalled`, `mixed`), exit 0. Repository-root
`git diff --check` and `git diff --cached --check` both exited 0 before the
implementation commit. The two checks and the committed path and Stage 4
status checks also form the final handoff commit verification.

## Storage contract for 4C2b

- The outer document uses `format: 2`. `baseline.state` is a standalone
  format-1 state image without history or moment fields; it represents reset
  or the legacy import high-water day. `baseline.history_count` marks the
  inherited prefix of `history`. Keep the baseline and this prefix intact
  when rebuilding projections. Legacy successes and refusals already belong
  to the baseline, so do not apply them again as post-baseline requests.
- `moments` is an append-only list in acceptance order. Each `{day, position,
  replay_key}` refers to a distinct successful entry in `idempotency`.
  `position` is the zero-based list index; `day` is the normalized request's
  day. Resolve the mutation with `request.path` and `request.body`; the key
  encodes `[caller.identity, idempotency_key]`. Order effects by `(day,
  position)`. Do not re-sort the stored log: a future `known=K` selects a
  prefix ending before the first accepted request with `day > K`.
- `day` is the highest accepted day (including the baseline), not the day of
  the final list element. Native reset uses `scan_floor=known_floor=0`; a
  legacy import fixes both floors at its original high-water day. They do
  not rise with subsequent requests, reopening, or format-2 import.
  `history_floor` is separate and continues to govern `as_of`.
- Rebuild current state and historical projections separately from cached
  HTTP responses. A successful commit saves the new moment and its replay
  entry together; a durable refusal saves only its replay entry. Preserve
  every original `response.status` and `response.body`, including refusal
  bodies, across recomputation as well as restart and transfer. Replay and
  reuse checks still precede stale-time checks. 4C2a leaves scan admission,
  recomputation and `known` reads for their assigned stages.

## Criterion 5 retry for `80b05c8`

Implementation: `5dc879c` — `fix(stage-4): match snapshots to successful mutation moments`,
following the first validation retry `d5bba7e`.

Validation pairs each post-baseline snapshot with one moment in effective
order `(day, position)`, using stored snapshot order to break day ties. Each
snapshot must contain exactly the new successful replay entries through that
moment, with the same request, response status, and cached body bytes as the
current replay map. For 4C2b, keep this effective success prefix in rebuilt
snapshots and carry over the original cached responses. The inherited prefix
and replay records are outside this comparison.

The new HTTP regression first reproduced five unexpected `204` responses:
swapping the day-3 snapshots, duplicating either snapshot over the other,
changing only the first release's referenced request, and changing only a
later copy of its cached response bytes. After the fix, every case returns
`422 validation_failed`. The regression compares export and state-file bytes,
checks that the day-3 summary still has zero open exposures, and retries the
original release to verify the same `201` status and body bytes. The existing
4C2a cases still cover the acceptance order `2, 4, 3`, inherited history and
retries, refusal persistence, legacy floors, and the original invalid imports.

Reran the three commands above from `stage-4` on Python 3.12.3. Each suite's
exit was captured, including the completion of one full run.

```text
Focused: Ran 10 tests in 5.814s — OK (exit 0)
Dispatch regressions: Ran 128 tests in 64.031s — OK (exit 0)
Full suite: Ran 360 tests in 179.452s — OK (exit 0)
```

The retry changes only `exposure_service/store.py`,
`tests/test_s4_c2a_moments.py`, and `RUN.md` under `stage-4/`. The working-tree
and staged whitespace checks, committed path check, and Stage 4 status check
passed after the implementation commit. Late scan admission, recomputation,
and `known` reads remain with 4C2b and 4C3.
