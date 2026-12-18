# 4C2b1 Builder handoff — effective scan projection

Resumed from `153f966` and kept the two preserved files as written. This
increment adds a domain helper and its tests; HTTP admission, persistence,
and the state format are unchanged.

## Contract for 4C2b2

`project_scan(state, deployment_id, report)` takes a coherent format-2
state, an existing deployment ID, and a normalized scan body (`day` and
`packages`) assumed to be accepted at the next position. It pairs native
snapshots and successful moments in effective `(day, position)` order. An
insertion on an existing day follows all accepted moments on that day. The
inherited prefix is already represented in the baseline.

- `insertion_index` is the slot in effective history, including the inherited
  prefix. `previous_history_index` is the original index of the preceding
  native snapshot, or `None` to use `baseline.state`.
- `inserted` and `current` are `ScanView`s for the insertion and end of the
  effective timeline. `later` lists `(original_history_index, ScanView)` for
  each following native snapshot in effective order. Each view owns only
  the target scan (`packages`, `last_scan_day`) and its open exposure
  lifetimes. The view dictionaries are detached from the inputs and from
  one another.
- `highest_day` is `max(state['day'], report['day'])`. Later scans use the
  normalized request bodies in the successful replay records. Admission,
  merging the views into full images, building replay prefixes, serializing
  responses, and publication are the caller's responsibility.

## Test evidence

- **Placement:** With a prior day-5 scan accepted after day 7, a proposed
  day-4 empty scan follows both existing day-4 moments (slot 5, predecessor
  4). The empty report clears packages. Suffix indices 5, 6, and 7 have
  scan days 5, 5, and 7 even though the prior late scan's cached response
  says day 7. Current and highest day remain 7. With no later target scan,
  the inserted report remains current at scan day 3 while the highest day
  stays 6.
- **Lifetimes:** An effective-order control confirms the clean day-3 scan
  closes the lifetime. The vulnerable day-5 scan reopens it with
  `opened_day=5, fix_by=12`; the severity amendment keeps day 5 and changes
  `fix_by` to 35. The other deployment's scans and lifetimes match the
  control. The same-day interruption checks closure, reopening at `(5, 35)`,
  loss of coverage after a range amendment, reopening at `(7, 37)`, and
  closure after withdrawal.
- **Baseline and isolation:** A scan at the imported day-6 baseline uses
  inherited deployment fields and keeps the day-3 opening and day-10
  deadline. A native amendment moves the deadline to day 33 without a new
  opening; the inherited snapshot prefix and earlier read remain intact.
  The isolation test mutates returned nested scan and lifetime data, checks
  that the current view and inputs are unchanged, compares export and state
  file bytes, and verifies exact plan and refusal retries. Patched mutation
  and planning entry points reject any resubmission or replanning during
  projection. A fresh stale HTTP scan still returns `409 stale_time`.

## Verification

Run from `stage-4` in this order, with bytecode writes disabled:

| Command | Completed output | Exit |
| --- | --- | --- |
| `python3 -m unittest tests.test_s4_c2b1_projection -q` | Ran 6 tests in 3.366s — OK | 0 |
| `python3 -m unittest discover -s tests -q` | Ran 367 tests in 183.141s — OK | 0 |

Discovery ran once and covered the 4C2a, deadline/history, and historical
read regressions. The separate regression invocation was skipped under the
Planner's recovery decision. No code or test edits were needed after the
focused run. The commit is gated on `git diff --check`,
`git diff --cached --check`, and the staged path allowlist. Verify the same
three paths in the commit and a clean Stage 4 status before handoff.
