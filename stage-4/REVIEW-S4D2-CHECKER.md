# 4D2 checker review — APPROVED

Reviewed `497bd9c774a02149cabd80569af26401f9af81e1` (parent `639bf1e`) against the six [4D2 checks](PLAN-S4-PLANNER.md#active-dispatch--4d2-accepted-risk-planning-and-failed-upgrades). Checks 1–5 remain passed on the unchanged implementation. **Check 6 passes on re-review at `571b04b`**: the committed [Builder handoff](HANDOFF-S4D2-BUILDER.md) resolves the sole blocker from `9affd9c`.

Scope: [SPEC-4](SPEC-4.md) criteria 15–16, the functional and determinism portions of 20, and the corresponding 22 coverage. This review does not sign off on combined transfer, the fleet-scale 1s budget, or direct service delivery (4E1, 4E2 and 4F respectively).

## 1. Plan day and pair scope (15, 20) — PASS

`http.py:346–351` passes the requested `day` to the selector. `planning.py:169–178,198–218` filters the ordinary candidates by `accepted_until(state, did, aid, day) is None`, using the inclusive pair lookup in `exposures.py:54–58`. The [focused tests](tests/test_s4_d2_accepted_planning.py) exercise `[0,0]` over HTTP: one slot produces no upgrades on day 0 and a fix on day 1 without an intervening scan. With one Wren slot and the same advisory on `a`, `b` and `c`, the fix is shared by `b` and `c`; covered `a` is omitted even though adding that row would cost no slot.

## 2. Scoring and ordinary retry (15, 20) — PASS

`planning.py:169–214,262–265` uses only uncovered open pairs for gain, closure count and ordinary retry ranking. For new-exposure penalties it subtracts **all** already-open pairs from the target's affected set, so a covered pair left open is not a new exposure. A genuinely new opening uses `deadline(plan_day, severity)` and sums weight only on uncovered days.

- `test_accepted_open_pair_does_not_score_or_count_after_expiry_in_lookahead`: the older `2.0.0` and newer `3.0.0` both close the uncovered exposure. Only `3.0.0` closes the second exposure, which favors it without acceptance (including the count-only case at severity 0). With acceptance the older target wins even when coverage ends before the lookahead ends.
- `test_new_exposure_penalty_uses_plan_day_opening_and_daily_coverage`: re-entry under `2.0.0` on day 14 is scored with a new deadline, not the old day-7 deadline. Over days 14–20, no acceptance or coverage through day 18 selects `3.0.0`; coverage through day 19 or 20 selects `2.0.0`.
- `test_rule_three_rejection_retries_only_uncovered_exposures`: the scored `5.0.0` needs a missing dependency. Ordinary retry sees only `HIGH` and `LOW` and selects the allowed `4.0.0` fix, not the older target that only closes the accepted pair. No joint search is needed.

## 3. Joint search and rule 3 (15, 20) — PASS

The joint walk uses the filtered exposure order, but eligible targets remain available as helpers even when their own package has no uncovered closure. The diff leaves combined incoming/outgoing requirement checks, strictly newer released/non-yanked target admission, windows, freezes and shared-slot accounting intact. It does not change the four closing-target or ten helper-target limits, fewest-rows-first ordering, or repeated walks.

The focused joint tests show that a feasible two-row set is not even searched for when both exposures are accepted. With only the helper's exposure accepted, neither row is independently valid, the pair is selected with two slots, and one slot yields no invalid partial result. Yanking or delaying the helper release, closing the window or freezing the deployment prevents the pair. An additional in-memory Wren probe confirmed that two shared targets already paid for by two other deployments can supply both rows for the uncovered joint objective (including its accepted helper), while a fully covered deployment is omitted. With only one slot no partial joint set is emitted; removing the intervals restores the fully covered deployment's two rows. The corrected probe exited 0; the first probe attempt stopped at fixture setup because the optional `acceptances` map had not been initialized.

## 4. Failed upgrade through HTTP (16, 22) — PASS

`test_failed_upgrade_is_replanned_until_a_real_fixed_version_scan` verifies that day-1 planning leaves installed `1.0.0`, `last_scan_day=0` and the exposure lifetime (`opened_day=0`, `fix_by=7`) unchanged. A different key on day 1 gives `409 already_planned`; a fresh day-2 plan proposes the same fix with no intervening scan. Reporting `2.0.0` on day 3 advances the last scan and closes the live exposure (it still appears `as_of=2`); day 4 proposes nothing. Both HTTP tests compare the export before and after each plan apart from `day`, `plans`, `history`, `moments` and `idempotency`. Exact retries after coverage expiry and after the fixed-version scan match the stored HTTP status and raw response bytes with the selector patched to fail if called; raw export bytes do not change on replay. This agrees with `mutations.py:94–115`, which checks replay before stale time and before the plan action.

## 5. Determinism (20) — PASS

`test_fresh_ordered_results_for_reordered_inputs_without_mutation` runs the selector twice each on the original fixture and on reversed advisory, release, scan, exposure and acceptance maps, deployment and package order, and interval order. The exact rows are `a/app`, `a/helper`, `z/app`, `z/helper`, all at `2.0.0`, and serialization of each input is unchanged. With no acceptances the open objective set is unchanged; inherited scoring, version ordering, shared-slot and joint-walk regressions pass in discovery. [RUN.md](RUN.md#4d2-accepted-risk-plans-and-failed-upgrades) documents D12, expiry, failed-upgrade replanning, replay and the focused command.

## 6. Verification and handoff — PASS

### Initial review (`9affd9c`)

Each requested suite ran once from `stage-4/` with `PYTHONDONTWRITEBYTECODE=1` (Python 3.12.3). Discovery was launched once and polled to completion; the Checker's temporary logs and exit files were removed.

| Command | Tests | Exit | Result |
| --- | ---: | ---: | --- |
| `python3 -m unittest tests.test_s4_d2_accepted_planning -q` | 9 | 0 | OK (1.688s) |
| `python3 -m unittest discover -s tests -q` | 398 | 0 | OK (227.864s) |

Stage 4 and the index were clean before the review was written. `git diff --check 497bd9c^ 497bd9c` exited 0. The candidate changes only the allowed `stage-4/exposure_service/planning.py`, `stage-4/tests/test_s4_d2_accepted_planning.py` and `stage-4/RUN.md`.

At the initial review, `git cat-file -e 497bd9c:stage-4/HANDOFF-S4D2-BUILDER.md` exited 128 (path absent), and the file was absent from the worktree. The passing Checker runs did not substitute for the missing Builder handoff.

### Re-review (`571b04b`)

- `git cat-file -e 571b04b:stage-4/HANDOFF-S4D2-BUILDER.md` exited 0. The handoff identifies the implementation, lists actual commands, counts, timings and exits, and maps evidence to all six checks. It reports 9 tests in 1.561s and 398 in 229.087s, both `OK` / exit 0, as Builder runs distinct from the independent Checker results.
- `git diff-tree --no-commit-id --name-status -r 571b04b` lists only `A stage-4/HANDOFF-S4D2-BUILDER.md`, an allowed path. The path-limited `git diff --exit-code 497bd9c 571b04b --` for `stage-4/exposure_service/planning.py`, `stage-4/tests/test_s4_d2_accepted_planning.py` and `stage-4/RUN.md` was silent (exit 0). The original implementation commit still changes only those three allowed paths.

Checker independently ran each command once on `571b04b`, from `stage-4/` on Python 3.12.3 with `PYTHONDONTWRITEBYTECODE=1`:

| Command | Tests | Exit | Result |
| --- | ---: | ---: | --- |
| `python3 -m unittest tests.test_s4_d2_accepted_planning -q` | 9 | 0 | OK (1.479s) |
| `python3 -m unittest discover -s tests -q` | 398 | 0 | OK (227.816s) |

Discovery was launched once and polled to completion. The temporary directory and all Checker run artifacts were removed. The working-tree, index, implementation-commit and handoff-commit `git diff --check` checks were silent with exit 0; Stage 4 and the index were clean before this note update. No unrelated artifacts were changed.

**4D2 is approved.** Planner can close 4D2 and dispatch 4E1. Combined transfer, fleet-scale timing and direct service delivery are not signed off here.
