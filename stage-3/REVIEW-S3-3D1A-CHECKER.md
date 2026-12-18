# S3-3D1A — BLOCKED at f404b05

Reviewed the commit and untracked `HANDOFF-S3-3D1A-BUILDER.md` against the resume plan, lines 21–36. Commands below run from the repo root.

1. **PASS (focused examples).** `cd stage-3 && python3 -m unittest tests.test_s3_3d1a_planning -q` — 2 tests OK. The first returns only app 3.0.0, skipping blocked app 2.0.0 and bad's only closing release.
2. **BLOCKED — ordinary compatibility.** The new compatibility case checks one package and only the first version, not multi-upgrade ordering. `cd stage-3 && python3 -m unittest tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 18 tests, 5 failures. With HEAD^ planning.py loaded in memory before importing the same tests, all 18 passed. HEAD failures (actual vs expected):
   - `test_s1d_planning.py:61` targets close all exposures: 10.0.0 vs 3.0.0.
   - `:77` new exposure penalty: 2.0.0 vs 3.0.0.
   - `:220` varying daily slots loss: 980 vs 340.
   - `test_s2c_slot_plans.py:39` criterion 17 crane: 1.0 vs 2.0.
   - `:61` criterion 18 shared target: 0 upgrades vs 3.
3. **PASS (focused example).** The second D1A test compares both complete outputs for equality and input state to its deep copy after both calls.
4. **BLOCKED.** `cd stage-3 && python3 -m unittest discover -s tests -q` timed out after 120 seconds; no complete passing result. The five failures above reproduce separately. `git diff --check` exited 0.
5. **PASS (ownership/reporting).** Commit contains only `exposure_service/planning.py` and `tests/test_s3_3d1a_planning.py` under stage-3. Only the stated Builder handoff was untracked before review. It reports the timeout and does not claim approval.

## Ordinary selection blockers

`planning.py:29–42,91–113`: the combination helper predates D1A; no new joint fallback was implemented or is required. But HEAD now feeds it all versions. It matches only package/ecosystem, sorts raw version strings and can return a different release than the requested candidate. It also treats prior upgrades as optional, then checks the union only after stopping the attempts.

Reproduce with `OrdinaryRule3SelectionTests` helpers: start each case with `fixture([deployment()])`, scan dep at day 0 with each listed package installed and released at 1.0.0, use one helper advisory per package fixed at 2.0.0, add releases below, `reconcile(state, 0, deployment_id='dep')`, then `select_upgrades(state, 0, slots)`:

- app only, releases 2.0.0 and 10.0.0, one slot: returns 10.0.0 instead of oldest eligible 2.0.0.
- app and bad, each with release 2.0.0; bad 2.0.0 requires app `[2.0.0, None)`, two slots: returns only app 2.0.0. Once app is chosen, bad is independently eligible with that prior plan. No joint search is needed.

Retest exact candidate selection against mandatory prior upgrades, multi-item compatibility and the full suite before D1B.

---

# S3-3D1A re-review — BLOCKED at a5be0a7

Reviewed the committed changes against the numbered D1A gates in `HANDOFF-S3-3D1-RESUME-PLANNER.md`. `HEAD` was `a5be0a7` and `stage-3/` was clean before this review update. No D1B implementation is in the reviewed diff.

1. **PASS for the focused blocked-release criterion.** The focused tests skip `app@2.0.0` and pick `app@3.0.0`, pass over the unclosable `bad` exposure, and cover both numeric version order and mandatory prior upgrades. The selector checks the exact attempted release with all prior upgrades on its deployment; it no longer searches subsets of prior upgrades or supplies unselected prerequisites.
2. **BLOCKED on ordinary behavior.** The no-block ordering case passes, and all five previously reported compatibility failures are fixed. However, the shared-target retry can discard an affordable, valid ordinary upgrade. In `planning.py:75–94`, alternatives are selected per member without considering slots, then the whole group is rejected when those retries produce too many distinct targets. Reproduce with `SlotSharingTests().make_state('wren', ['1.0.0','2.0.0','3.0.0'], '1.0.0', ['a','b'])`; make `wren/libz@2.0.0` require `dep-lib >= 2.0.0` and add `wren` scan entries for `dep-lib@2.0.0` on `a`, `dep-lib@1.0.0` on `b`. `combined_requirements_hold` allows `a/libz@2.0.0` and `b/libz@3.0.0` separately, but `select_upgrades(state, 0, 1)` returns `[]` (two slots returns both). The pre-D1A selector at `c4687a9` returns `a/libz@2.0.0` with one slot. No joint change is needed to take at least one valid target; the empty plan violates the slot-fill rule.
   - **Oldest-versus-scored policy needs clarification.** `planning.py:79–85` tries the scored target before older versions even when both are allowed. With `test_s1d_planning` fixture helpers, release `pkg` at `1.0.0`, `2.0.0`, `3.0.0` and scan at `1.0.0`; advisory `A` (severity 90) fixes at `2.0.0`, `B` (severity 10) at `3.0.0`, with no requirements. With one slot the result is `3.0.0` although `2.0.0` is allowed and closes the higher-weight exposure `A`. This preserves aggregate scoring but does not demonstrate D16/the stated oldest-for-the-selected-exposure behavior. Planner should clarify how that rule applies to the scored selector without silently undoing the Stage 1/2 compatibility requirement.
3. **PASS.** The focused repeatability case compares full ordered outputs from identical requests and checks the untouched input against its deep copy.
4. **BLOCKED on the full-suite gate.** Independent runs from `stage-3/`:
   - `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans -q` — 19 tests, exit 0.
   - Same command with `tests.test_s3_3a_planning` appended — 24 tests, exit 1, one failure.
   - `python3 -m unittest discover -s tests -q` — completed with captured exit 1; 296 tests in 157.291s, one failure.
   - `git diff --check` and `git diff --check c4687a9 a5be0a7` (repo root) — exit 0.
   - Both failing runs hit `test_s3_3a_planning.SelectorRegressionTests.test_simultaneous_three_upgrade_fix_and_two_slot_limit` at line 65: with three slots, actual `[]`, expected `api@2.0.0`, `libz@1.1.0`, `worker@2.0.0` atomically. Only `libz` is exposed; its single change breaks both installed clients' requirements. I separately ran this test with `c4687a9`'s `planning.py` loaded in memory; it passed. This is a regression relative to the pre-D1A baseline, even though the test predates D1A. It exposes a conflict between removing the old combination behavior and requiring a green suite before D1B. Do not waive the gate or weaken the test; Planner needs to resolve the sequencing within the agreed scope.
5. **BLOCKED on the literal commit scope; reporting verified.** The handoff accurately reports commands, results, and limitations; unrelated worktree changes were untouched. `git diff --name-status f404b05 a5be0a7` shows the implementation and test edits, the new Builder handoff, and `A stage-3/REVIEW-S3-3D1A-CHECKER.md`. The prior review text was preserved, but its addition to the Builder commit is outside the enumerated Builder files. Planner should explicitly resolve that scope exception without discarding the review record.

**Disposition:** No D1A approval; do not dispatch D1B. Resolve the scope/suite and selection-policy questions with Planner, fix the ordinary shared-slot retry regression, and return for re-review.

---

# S3-3D1A retry intake — BLOCKED at `a5be0a7`

Against `HANDOFF-S3-3D1A-RETRY-PLANNER.md` (D20–D23), `git log --oneline a5be0a7..HEAD` returned no commits. There are unstaged edits to `exposure_service/planning.py` and `tests/test_s3_3d1a_planning.py`, but the Builder handoff is unchanged from `a5be0a7`. This verdict tests the named commit, not the working draft. I used a temporary `git archive a5be0a7 stage-3` extraction inside the repo.

1. **Partial; retry not verified.** The existing focused cases pass in the combined run below, including fixed prior selections and blocked-release retry. The named commit has no per-exposure oldest-first retry or D21 A/B test; its retry orders alternatives across all closing releases together.
2. **Blocked.** Repeated the wren split reproduction above using `SlotSharingTests.make_state`: one slot returned `[]` rather than `a/libz@2.0.0`; two returned `a/libz@2.0.0`, then `b/libz@3.0.0`. The existing Stage 1/2 tests passed in the combined run. Retry-level paid-target sharing, determinism and input immutability remain to be checked on the submitted commit.
3. **Blocked.** From the archived `stage-3/`, `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` ran 24 tests (exit 1). The sole failure was the unchanged `test_simultaneous_three_upgrade_fix_and_two_slot_limit`: three slots returned `[]`, so the test did not reach its two-slot assertion. The invalid-union regression passed, but the named commit lacks the separate bounded compatibility fallback required by D20.
4. **Blocked.** The prior independent full run on this same commit (recorded above) completed with exit 1; no new full run claimed at intake. `git diff --check` and `git diff --check f404b05 a5be0a7` passed. There is no committed retry diff to check yet.
5. **Blocked on handoff.** D23 accepts the historical Checker note in `a5be0a7` for provenance only. No post-`a5be0a7` Builder commit or updated handoff with exact test commands, results and limitations is present. Only this Checker review was edited for the verdict.

**Disposition:** Keep D1B on hold. Continue the existing D1A retry; no duplicate dispatch. Review the committed retry once the Builder hands it off.

---

# S3-3D1A retry — APPROVED at `6ba1361`

Independently checked D20–D23 and the five retry gates on the submitted `73792f9` snapshot (implementation/tests `6ba1361`). The later `017ced4` updates only the Builder handoff; I reviewed it separately. Tests ran from `stage-3/` in a clean archive of the submitted code with the sibling `stage-2/` from the same revision available for import tests. This verdict supersedes the blocked intake at `a5be0a7`.

1. **PASS — ordinary selection (D21).** The ordinary path validates exact releases with all prior upgrades on the deployment fixed and adds no unselected prerequisites. The A/B test pins oldest-first for A to `2.0.0` and public scored selection for both to `3.0.0`. The public retry tests show that a blocked oldest release is skipped, a higher-weight exposure takes precedence over another exposure's older fix, and the walk falls through when that exposure has no eligible fix.
2. **PASS — slots, ordering and immutability (D22).** The wren split returns only `a/libz@2.0.0` at one slot and adds `b/libz@3.0.0` at two. Swapping deployment roles confirms that valid original targets precede divergent retries. The cross-group case confirms zero-cost sharing after slots are exhausted. The tests compare repeated ordered results and verify the input is unchanged; Stage 1/2 scoring, slots and ordering regressions passed.
3. **PASS — bounded compatibility (D20).** The separate post-ordinary sweep uses only one legacy scored target per installed package and the sorted 12-option cap; it checks the whole set against fixed prior upgrades and charges only unpaid targets. The unchanged atomic test passes at three slots and rejects the set at two; the unchanged invalid-union test passes. No general all-release search or repeated recomputation is included.
4. **PASS — independent commands.** All exited 0:
   - `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 31 tests in 2.458s, `OK`.
   - `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` — 2 tests in 0.091s, `OK`.
   - `python3 -m unittest discover -s tests -q` — 303 tests in 151.934s, `OK`, exit captured on completion.
   - From repo root, `git diff --check`, `git diff --check a5be0a7 73792f9`, and `git diff --check a5be0a7 017ced4` — no output. The committed diff for `stage-3/tests/test_s3_3a_planning.py` was empty.
5. **PASS — scope and handoff (D23).** `git log --name-status a5be0a7..73792f9` lists only `planning.py`, `test_s3_3d1a_planning.py`, and the Builder handoff. `git diff --name-status 73792f9 017ced4` lists only the Builder handoff. The historical out-of-scope Checker note addition at `a5be0a7` remains intact under the provenance-only exception. The Builder handoff records commands, results, and limits; no prior test assertions were removed. This review appends only to the Checker note.

**Disposition:** D1A approved. Planner may dispatch D1B; D2 remains on hold. D1B's general joint search and criterion 24's repeated recomputation were not approved by this review.

---

# S3-3D1A retry — APPROVED at `017ced4`

Fresh verification on an archive of `017ced4`, including sibling `stage-2/` from the same commit. The `a5be0a7` intake did not review the completed retry. This review confirms the earlier approval of the code at `6ba1361`; `017ced4` changes only the Builder handoff relative to `73792f9`.

1. **PASS — ordinary selection (D21).** The ordinary path checks the exact candidate with every prior upgrade on its deployment held fixed, without introducing prerequisites. Focused tests pin blocked-release skipping, numeric version order, and skipping an unclosable exposure. D21's fixture shows `2.0.0` oldest for A and `3.0.0` scored for both A and B, and public retry coverage demonstrates per-exposure priority and fall-through.
2. **PASS — shared slots (D22).** One slot buys only `a/libz@2.0.0`; two add `b/libz@3.0.0`. The swapped-role case checks original-target priority, and the cross-group case checks joining an already-paid target when no slots remain. Repeated ordered outputs and unchanged input are asserted; the Stage 1/2 regressions passed.
3. **PASS — atomic compatibility (D20).** The post-ordinary sweep is separate and uses one scored target per installed package with the legacy 12-option cap. It preserves prior selections and validates the full affordable union before committing it. The unchanged three-slot success, two-slot rejection, and invalid-union regression pass. No all-release joint search or repeated walk is implemented.
4. **PASS — independent commands.** From the archived `stage-3/`:
   - `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 31 tests in 2.471s, `OK`, exit 0.
   - `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` — 2 tests in 0.068s, `OK`, exit 0.
   - `python3 -m unittest discover -s tests -q` — 303 tests in 153.177s, `OK`; exit 0 captured on completion. An initial stage-3-only archive lacked the sibling Stage 2 service and errored in the real import test; the complete archive above corrected the test setup without changing code or tests.
   - From repo root, `git diff --check`, `git diff --check a5be0a7 017ced4`, and `git diff --exit-code c4687a9 017ced4 -- stage-3/tests/test_s3_3a_planning.py` — no output, exit 0.
5. **PASS — ownership and handoff (D23).** Per-commit and aggregate diffs from `a5be0a7` to `017ced4` list only `planning.py`, `test_s3_3d1a_planning.py`, and the Builder handoff. No existing assertion was weakened. The handoff records commands, results, and limitations. The historic provenance exception was not repeated; this verification appends only to the Checker review.

**Disposition:** D1A approved at `017ced4`. Planner may dispatch D1B. D2 remains on hold, and D1B's general joint search and repeated recomputation are not covered by this verdict.

### Recheck after the D1B dispatch (`170a582`)

**D1A approval confirmed.** I independently reviewed `6ba1361` in a clean archive of `017ced4`. Criterion 23 passes for D1A: the scored proposal is checked at its exact release with prior rows fixed, and the retry tries eligible closing releases oldest-first for each exposure in priority order. The D1A ordinary-selection portion of criterion 24 passes: valid original members precede divergent retries and distinct shared targets are charged once, including when no slots remain. The separate legacy sweep preserves the unchanged atomic and invalid-union tests without expanding the 12-option universe. Criterion 24's general joint search and repeated walks remain D1B work; criterion 25 is not reviewed here.

From archived `stage-3/`, `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` ran 31 tests in 2.488s, `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` ran 2 in 0.069s, and `python3 -m unittest discover -s tests -q` ran 303 in 151.412s. All returned `OK`, exit 0; full discovery's exit was captured after completion.

From the root, `git diff --check`, `git diff --check a5be0a7 017ced4`, and `git diff --check a5be0a7 HEAD` passed. The retry range through `017ced4` contains only the two code/test files and the Builder handoff; `git diff --exit-code c4687a9 017ced4 -- stage-3/tests/test_s3_3a_planning.py` confirmed the original regressions are unchanged. HEAD `170a582` adds only the Planner's D1B dispatch after `017ced4`, not code or tests. Proceed under that dispatch; do not duplicate it or open D2.

---

# S3-3D1A — BLOCKED at `f404b05` (independent historical recheck)

**Scope:** `HANDOFF-S3-3D1-RESUME-PLANNER.md:21–36` only: criterion 23 and the ordinary-selection part of criterion 24. This verdict applies only to `f404b05`; it does not revisit the later retry approvals above. Joint fallback is D1B and is neither requested nor a prerequisite for resolving the blockers below. `_best_allowed_set` predates D1A; the issue here is that the D1A diff broadens its inputs and uses it to drive ordinary selection, not that it lacks a new joint fallback.

1. **BLOCKED — ordinary candidate validation.** The focused blocked-release test passes (`app@3.0.0` selected; blocked `app@2.0.0` and unclosable `bad` omitted), but it does not cover the following independently reproduced cases. At `stage-3/exposure_service/planning.py:28–41,91–114` in `f404b05`, `_best_allowed_set` matches only package/ecosystem, sorts raw version strings, and treats already chosen rows as optional members of a size-limited combination. The caller stops at the first returned set and only then validates its union with the prior plan.
   - **Oldest eligible release:** Using `OrdinaryRule3SelectionTests` fixture helpers, install `app@1.0.0` on `dep`, publish `app@2.0.0` and `app@10.0.0` on day 0 with no requirements, and give `app` one advisory fixed at `2.0.0`. Reconcile day 0 and call `select_upgrades(state, 0, 1)`. It returns `app@10.0.0`, not `app@2.0.0`, which separately passes `combined_requirements_hold`.
   - **Prior selections must be held fixed:** In the same fixture, install `app@1.0.0` and `bad@1.0.0`. Each has one equal-weight advisory fixed at its only upgrade, `2.0.0`. Set `bad@2.0.0` to require `app` in `[2.0.0, ∞)`. Reconcile day 0 and call `select_upgrades(state, 0, 2)`. It returns only `app@2.0.0`; `combined_requirements_hold` returns `True` for both rows. After `app` is chosen, `bad` needs only one additional slot and no unselected prerequisite. The search instead limits the entire combination to the single remaining slot and cannot include the already-paid `app` row.
2. **BLOCKED — Stage 1/2 compatibility and ordering evidence.** The single-package D1A compatibility fixture does not establish multi-upgrade ordering. The existing compatibility run fails at these archived source locations (actual → expected):

   | Test / location | Actual → expected |
   | --- | --- |
   | `test_s1d_planning.py:61`, `test_targets_close_all_exposures_and_avoid_newest_advisory_trap` | `10.0.0` → `3.0.0` |
   | `test_s1d_planning.py:77`, `test_new_exposure_penalty_and_hard_fill_even_when_net_benefit_negative` | `2.0.0` → `3.0.0` |
   | `test_s1d_planning.py:220`, `test_loss_beats_starting_policy_with_varying_daily_slots` | `980` → `340` |
   | `test_s2c_slot_plans.py:39`, criterion 17, `ecosystem='crane'` | `{'1.0'}` → `{'2.0'}` |
   | `test_s2c_slot_plans.py:61`, criterion 18 | `0` → `3` upgrades |

   Baseline control: all 18 of the same archived tests passed in 2.516s (exit 0) when only `planning.py` was replaced in memory before loading the test modules, using `git show f404b05^:stage-3/exposure_service/planning.py`.
3. **PASS — focused determinism and input immutability.** `test_ordinary_compatibility_and_determinism_without_rule3_block` compares the complete ordered outputs of two identical calls, then checks the input against its pre-call deep copy.
4. **BLOCKED — full-suite gate.** Independent commands and exact results below. Full discovery completed with the same five compatibility failures, no errors; it did not time out.
5. **BLOCKED — handoff provenance; commit ownership passes.** `git diff-tree --no-commit-id --name-status -r f404b05` lists only `M stage-3/exposure_service/planning.py` and `A stage-3/tests/test_s3_3d1a_planning.py`. At intake, `git rev-parse --short HEAD` returned `d4c77e9`, not `f404b05`. `git ls-files stage-3/HANDOFF-S3-3D1A-BUILDER.md` returned that path: the available handoff is tracked and names the later retry `6ba1361`, based on `a5be0a7`. It is not the stated untracked handoff for `f404b05`, so the original Builder command/results/limitations record could not be verified. No checkout or unrelated edits were made.

### Independent commands and results

Test commands were run at `f404b05` in an isolated `git archive` extraction with sibling `stage-1/` and `stage-2/` from the same commit. The `cd stage-3 && python3 -m unittest discover -s tests -q` gate was run from that archive, with the exit status captured after completion.

| Exact command (from the live repo root unless noted) | Result |
| --- | --- |
| `cd .s3-d1a-f404b05-6skasonv/stage-3 && python3 -m unittest tests.test_s3_3d1a_planning -q` | Exit 0; `Ran 2 tests in 0.001s`; `OK`. |
| `cd .s3-d1a-f404b05-6skasonv/stage-3 && python3 -m unittest tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` | Exit 1; `Ran 18 tests in 2.471s`; `FAILED (failures=5)`. |
| `cd .s3-d1a-f404b05-6skasonv/stage-3 && python3 -m unittest discover -s tests -q` | Exit 1; `Ran 292 tests in 151.787s`; `FAILED (failures=5)`. |
| `git diff --check` | Exit 0; no output. |
| `git diff --check f404b05^ f404b05` | Exit 0; no output. |

**Disposition:** Return the `f404b05` submission to Builder for the ordinary-selection and compatibility blockers, and reconcile the handoff revision with Planner. Preserve this review and the later verdicts above. Do not dispatch D1B from this review.

---

## S3-3D1A archived retry — approval confirmed at `017ced4`

Reviewed the `1a00b26` Builder handoff against gates 1–5 in [the retry dispatch](HANDOFF-S3-3D1A-RETRY-PLANNER.md) (D20–D23). I ran the tests independently on Python 3.12.3 in a clean `git archive 017ced4 stage-1 stage-2 stage-3` extraction. The archived implementation and D1A tests match `6ba1361`; later stages on `main` were not the test target.

1. **PASS — ordinary rule-3 selection (D21).** The ordinary path validates the exact release with every prior upgrade on its deployment fixed, without adding unselected prerequisites. The tests skip blocked `app@2.0.0` and the unclosable `bad` exposure, and check ecosystem version order, per-exposure priority, and fall-through. In the A/B case, `2.0.0` is oldest for A, while the public scorer chooses `3.0.0` for both.
2. **PASS — shared slots, order, and immutability (D22).** One slot returns only `a/libz@2.0.0`; two add `b/libz@3.0.0`. Swapping deployment roles confirms original-target priority. A deployment can join an already-paid target with no slots left. The tests compare exact ordered results on repeated calls and check the input is unchanged. The Stage 1/2 scoring, slot, and ordering regressions pass.
3. **PASS — bounded atomic compatibility (D20).** The separate sweep uses one scored target per installed package and the legacy sorted 12-option cap. It adds only a whole, affordable set that closes an exposure and remains valid with prior rows held fixed. The unchanged atomic test accepts the three-slot set and rejects it at two slots; the unchanged invalid-union test passes. This is not an all-release search or a repeated ordinary walk.
4. **PASS — test and diff gates.** Independent runs from archived `stage-3/`:

   | Command | Result |
   | --- | --- |
   | `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` | Exit 0; `Ran 31 tests in 2.540s`; `OK`. |
   | `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` | Exit 0; `Ran 2 tests in 0.084s`; `OK`. |
   | `python3 -m unittest discover -s tests -q` | Exit 0 captured after completion; `Ran 303 tests in 158.154s`; `OK`. |

   From the repo root, `git diff --check`, `git diff --check a5be0a7 017ced4`, and `git diff --check 1a00b26^ 1a00b26` passed. `git diff --exit-code c4687a9 017ced4 -- stage-3/tests/test_s3_3a_planning.py` confirmed the original selector regressions were unchanged.
5. **PASS — scope and handoff (D23).** Per-commit and aggregate diffs for `a5be0a7..017ced4` list only `planning.py`, `test_s3_3d1a_planning.py`, and the Builder handoff; no existing test assertion was removed. `1a00b26` changes only that handoff, which names the revision, commands, results, and remaining limits. The historical Checker-note addition at `a5be0a7` remains intact under the provenance-only exception. This verification appends only to the Checker note and preserves all earlier entries.

**Disposition:** S3-3D1A remains approved at `017ced4`. This does not re-review D1B's general joint search and repeated walks or D2's performance criterion. The D1B dispatch already exists at `170a582`; no new dispatch or reopening is needed.
