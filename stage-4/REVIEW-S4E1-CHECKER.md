# 4E1 Checker review — APPROVED

Reviewed candidate `3b1f11f` (test and operating notes `701728b` / `eb78eae`, immediate base `345abc4`) against the six [4E1 dispatch checks](PLAN-S4-PLANNER.md#active-dispatch--4e1-complete-transfer-verification). The [Builder follow-up](HANDOFF-S4E1-BUILDER.md) clears the handoff blocker recorded in `b214c1d`. Checks 1–6 now pass independently. Scope: [SPEC-4](SPEC-4.md) criteria 17–19 and the transfer portion of 22.

## 1. Genuine Stage 3 upgrade (17) — PASS

The [HTTP test](tests/test_s4_e1_transfer.py#L123) runs the frozen Stage 2 and Stage 3 entry points in separate temporary stores. Stage 3 imports the actual Stage 2 response at day 2, adds a release with a `lib` dependency and two open exposures, records a day-5 plan, and exports format 1. Stage 4 receives those untouched bytes and returns `204`. The test compares every inherited export field other than the format marker, pins the baseline and inherited history, and verifies there are no new moments or acceptance intervals. Both advisory GETs add the two null amendment/withdrawal fields. Current and `as_of=3` exposures, summary and deployment reads match Stage 3 apart from the new `accepted_until: null` exposure field.

## 2. Distinct floors and exact legacy replay (17–18) — PASS

The exported floors are `history_floor=2`, `scan_floor=5`, `known_floor=5`. At head 6, a fresh day-4 scan gives `409 stale_time` despite being within the 14-day window. A day-5 scan succeeds, leaving the head at 6 and the inherited snapshots and baseline intact. `as_of=1` gives `422 validation_failed` on all three read routes; both exposures and summary reject `as_of=3&known=4` and accept `as_of=3&known=5`, matching the plain historical read. The test repeats the floor checks after source restart and format-2 transfer into the restarted recipient. Each fresh day-4 refusal is still within the ordinary window and adds only its replay entry.

The original Stage 3 publications, day-3 scan, day-5 plan and `409 unknown_release` refusal are captured before export. Retrying them after Stage 4 advances, and again across restarts and transfer, matches each original HTTP status and raw body, including the legacy publication shape without the two new fields.

## 3. One combined history (19) — PASS

In the same migrated quarter, the day-7 amendment changes `RISK`'s deadline from 33 to 10 without changing its opening day, and `RETIRED` is present on day 7 but absent on day 8. The day-10 exploit flag with `since=8` appears in the corrected day-8 read, not in `as_of=8&known=9`. A day-9 scan is accepted after the day-11 scan: the corrected day-9 exposures and summary show zero open exposures and zero risk, while `known=10` reproduces both original responses (one open exposure, risk 4500). The `[12,13]` acceptance yields `accepted_until=13` and a day-13 one-slot plan with no upgrades. The combined fixture saves representative current, historical and known reads, native successes and a durable `409 withdrawn` refusal.

## 4. Round-trip and equivalent continuation (19) — PASS

The source reopens on its original file and reproduces the complete decoded export. An independently initialized recipient imports the source's untouched format-2 response into a different state path. Its complete decoded export matches before and after reopening, including floors, baseline, inherited and native snapshots, moment order, acceptance intervals, plans and cached response strings. The saved reads and original legacy/native retries match status and bytes without changing either the raw export or the corresponding disk bytes.

Both stores then accept the same fresh day-10 late scan. It opens `RISK` in the corrected day-10 view (`fix_by=17`, exploited, summary risk 4500), while `known=12` retains the prior view. The fresh day-14 one-slot plan on each recommends exactly `dep/lib` plain `2.0.0` after the acceptance expires, without changing the installed `1.0.0`. New responses, complete resulting exports and subsequent reads agree, and old plan responses still replay exactly.

## 5. Atomic invalid-transfer refusal (19, inherited SPEC.md 31) — PASS

The test shortens only the live interval in a copy of the combined export from `[12,13]` to `[12,12]`. The interval remains well-formed but disagrees with the accepted moment. HTTP import returns `422 validation_failed`; the recipient's raw export and state-file bytes are unchanged. Stores and fixtures are temporary; no state exports are committed. The inherited malformed-import and genuine-export replay regressions are unchanged and passed in discovery.

## 6. Verification and handoff (22) — PASS

`3b1f11f` changes only the Builder handoff. It now records the standalone focused run at `b214c1d` (1 test in 1.755s, exit 0) and the saved discovery at `eb78eae` (399 tests in 194.516s, exit 0). The tests and runtime are unchanged from those revisions, and the Builder's temporary discovery directory is absent.

Checker independently ran both commands once from `stage-4/` at `3b1f11f` with Python 3.12.3 and `PYTHONDONTWRITEBYTECODE=1`:

| Command | Tests | Test time | Result |
| --- | ---: | ---: | --- |
| `python3 -m unittest tests.test_s4_e1_transfer -q` | 1 | 2.365s | `OK`, exit 0 |
| `python3 -m unittest discover -s tests -q` | 399 | 228.472s | `OK`, exit 0 |

Discovery was launched once and polled to completion. Checker removed its temporary run directory. `git diff --check`, `git diff --cached --check` and `git diff --check 345abc4..3b1f11f` exited 0; Stage 4 and the index were clean before writing this review. The Builder range contains only `tests/test_s4_e1_transfer.py`, the transfer procedure and focused command in [RUN.md](RUN.md#4e1-quarter-transfer-verification), and the Builder handoff. The remaining path in the range is the previous Checker review. No runtime files, inherited tests or frozen stage sources changed.

Planner may close 4E1 and dispatch 4E2. This does not sign off on the integrated coverage audit, fleet-scale timing, delivery documentation or the 4F live persistence exercise.
