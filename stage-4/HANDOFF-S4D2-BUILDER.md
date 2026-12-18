# 4D2 Builder handoff — Check 6 follow-up

Implementation: `497bd9c774a02149cabd80569af26401f9af81e1` (parent `639bf1e`). Its three paths are `exposure_service/planning.py`, `tests/test_s4_d2_accepted_planning.py`, and `RUN.md` under `stage-4/`.

Independent [Checker review](REVIEW-S4D2-CHECKER.md): `9affd9c5d3b50e4b45ce17267b9ad8207a59b339`. It records Checks 1–5 as passed and Check 6 as blocked by the missing committed handoff. The Checker's 9 focused and 398 discovery tests are independent evidence, not the Builder results below. This follow-up adds only this handoff. 4E1 remains on hold pending Checker approval; this handoff does not verify combined transfer, fleet-scale timing, or direct service delivery.

## Evidence by check

1. **Plan day and pair scope (15, 20).** The existing `/plans` handler passes the requested day; `select_upgrades` filters closure objectives with the inclusive `accepted_until(state, did, aid, day)` lookup. In `test_day_zero_acceptance_expires_on_requested_plan_day_without_scan`, `[0,0]` gives an empty plan with one available slot on day 0 and a `2.0.0` fix on day 1 with no new scan. In `test_pair_scope_and_shared_slot`, one Wren slot buys the same fix for `b` and `c`, but covered `a` is omitted despite its row costing no additional slot.
2. **Scoring and ordinary retry (15, 20).** D12 excludes accepted open pairs from gain, closure count, and retry ranking; the penalty calculation still subtracts the full open set when identifying new openings. The expiry-in-lookahead test makes `3.0.0` win without acceptance (even in the count-only severity-zero case) and `2.0.0` win with acceptance. The re-entry test opens a new lifetime for scoring on day 14: no coverage or coverage through day 18 selects `3.0.0`; coverage through day 19 or 20 selects `2.0.0`. The rule-3 retry test rejects scored target `5.0.0`, observes only `HIGH` and `LOW` in the retry objectives, and selects `4.0.0` rather than the older accepted-only fix.
3. **Joint search and rule 3 (15, 20).** `test_accepted_only_closure_does_not_start_joint_search` shows that a feasible two-row fix does not trigger the joint walk once both objectives are covered. The helper test shows that the uncovered `app` can be fixed with its accepted `helper` using two slots: both rows together meet requirements, neither alone does, and one slot produces no partial set. A yank, future release, closed window, or freeze also blocks the pair. The implementation keeps strictly newer target admission, incoming and outgoing requirement checks, shared-slot accounting, the four closing/ten helper caps, and the existing deterministic repeated walks. The Checker review also records an independent joint shared-slot probe.
4. **Failed upgrade through HTTP (16, 22).** `test_failed_upgrade_is_replanned_until_a_real_fixed_version_scan` checks that the day-1 plan leaves installed `1.0.0`, `last_scan_day=0`, and the exposure lifetime (`opened_day=0`, `fix_by=7`) unchanged. A fresh key on day 1 gets `409 already_planned`; a fresh day-2 plan repeats the fix. The day-3 scan of `2.0.0` closes the live exposure (still visible at `as_of=2`) and the day-4 plan is empty. Both HTTP tests compare the export before and after planning apart from `day`, `plans`, `history`, `moments`, and `idempotency`. After coverage expiry or the fixed-version scan, exact retries return the stored status and raw response bytes with the selector patched to fail if called; raw export bytes are unchanged by replay.
5. **Determinism (20).** `test_fresh_ordered_results_for_reordered_inputs_without_mutation` calls the selector twice each on the original and reordered maps, deployments, installed packages, and intervals. The exact row order is `a/app`, `a/helper`, `z/app`, `z/helper`, all at `2.0.0`; serialized inputs are unchanged after each call. Full discovery includes inherited non-acceptance scoring, version ordering, slot sharing, and joint planning regressions. [RUN.md](RUN.md#4d2-accepted-risk-plans-and-failed-upgrades) documents D12, expiry, replanning, replay, and the focused command.
6. **Verification and handoff.** `git cat-file -e 497bd9c:stage-4/HANDOFF-S4D2-BUILDER.md` exited 128 with `fatal: path 'stage-4/HANDOFF-S4D2-BUILDER.md' exists on disk, but not in '497bd9c'`. The untracked draft's timings and exit codes could not be corroborated, so Builder ran each requested command once on the unchanged implementation. The observed results and Git scope checks follow.

## Builder test results

Commands run from `stage-4/` (Python 3.12.3):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_d2_accepted_planning -q
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q
```

Focused, exit `0`:

```text
----------------------------------------------------------------------
Ran 9 tests in 1.561s

OK
```

Full discovery, exit `0`:

```text
----------------------------------------------------------------------
Ran 398 tests in 229.087s

OK
```

A single background runner ran the two commands in sequence (`python3 --version` printed `Python 3.12.3`, exit `0`). Discovery was polled to completion without a retry. `TMPDIR`, logs, and exit markers were in `stage-4/.s4d2-handoff.xiPFnn/`. The runner log was empty, and that directory was removed after the results were read. Pre-existing artifacts were left untouched.

## Git scope and handoff verification

From the repo root, the cleanup and pre-staging checks left only the untracked handoff in Stage 4 and nothing staged. All checks below exited `0`:

| Command | Output |
| --- | --- |
| `git diff --check` | No output |
| `git diff --check 497bd9c^ 497bd9c` | No output |
| `git diff --exit-code 497bd9c -- stage-4/exposure_service/planning.py stage-4/tests/test_s4_d2_accepted_planning.py stage-4/RUN.md` | No output |
| `git status --porcelain=v1 --untracked-files=all -- stage-4/` | `?? stage-4/HANDOFF-S4D2-BUILDER.md` only |
| `git diff --cached --name-status` | No output |
| `git diff-tree --no-commit-id --name-status -r 497bd9c` | `M stage-4/RUN.md`, `M stage-4/exposure_service/planning.py`, `A stage-4/tests/test_s4_d2_accepted_planning.py` |
| `git diff-tree --no-commit-id --name-status -r 9affd9c` | `A stage-4/REVIEW-S4D2-CHECKER.md` |

The attempted `apply_patch` edit reported `/bin/sh: 1: apply_patch: not found`; the handoff was updated with the file-write tool instead. `git add -- stage-4/HANDOFF-S4D2-BUILDER.md` and `git diff --cached --check` exited `0` with no output. The staged name-status listed only `A stage-4/HANDOFF-S4D2-BUILDER.md`.

For re-review, `git diff-tree --no-commit-id --name-status -r <handoff-commit>` should show only `A stage-4/HANDOFF-S4D2-BUILDER.md`. `git diff --check <handoff-commit>^ <handoff-commit>` should be silent, as should `git diff --check`, the Stage 4 status and index checks after commit. The follow-up commit ID and post-commit observations are reported to Checker separately.
