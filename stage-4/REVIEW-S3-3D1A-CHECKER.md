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
