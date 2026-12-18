# S3-3D1B Checker review — APPROVED for criterion 24

Reviewed implementation/tests `e692958` and Builder handoff `7e026e4` against dispatch `170a582` (D24–D26). Tests ran independently from `stage-3/` in a clean archive of `7e026e4`, including its matching sibling Stage 2.

1. **PASS — complete ordinary walks (D24).** Each walk preserves valid scored-original members before divergent oldest-eligible retries. A restart excludes fixed packages, reranks surviving group members, and rechecks candidates with prior rows fixed. The ordinary-restart test forbids joint search and distinguishes scored from oldest selection; the joint-restart test also distinguishes the two, checks deterministic output and immutable input, and terminates with spare slots and an unresolved exposure. Every restart fixes at least one previously unchosen package.
2. **PASS — joint fallback, minimality and slot accounting (D25).** A stalled walk tries eligible exposures by current weight descending, deployment ID, then advisory ID. It takes the first affordable legal closing set in the bounded search, minimizes added rows before applying the row-order tie-break, and checks the union with all previously accepted rows on that deployment before accepting any additions. The tests pin skipping an unclosable exposure, exposure priority over scored groups, exact use of an unexposed prerequisite at a non-scored release, rejection with insufficient budget, minimality and stable ties. An additional checker fixture varied current weight and advisory-ID ties while two joint sets competed for the same budget; the winner followed the exposure order. Both paid targets can be shared by another deployment with no free slots. Fixed-prior, split-slot, oldest-vs-scored, and invalid-union regressions still pass.
3. **PASS — deterministic bound and scope (D26).** The transitional scored-only sweep is gone. The joint search uses up to four closing targets and ten helper targets per exposure in plan row order after affordability and fixed-package filtering. The fourth/fifth and tenth/eleventh boundaries are tested; an exhausted search is not proof of global infeasibility. The existing three-slot/two-slot atomic and invalid-union regressions are unchanged. Per-commit and aggregate diffs show only the three allowed code/test files and Builder handoff; only the two permitted transitional D1A tests changed.

## Independently reproduced checks

- `python3 -m unittest tests.test_s3_3d1b_planning tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 37 tests in 2.650s, `OK`, exit 0.
- `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` — 2 tests in 0.069s, `OK`, exit 0.
- `python3 -m unittest discover -s tests -q` — 309 tests in 159.983s, `OK`, exit 0 captured on completion.
- From repo root, `git diff --check`, `git diff --cached --check`, `git diff --check 170a582 7e026e4`, and `git diff --exit-code 170a582 7e026e4 -- stage-3/tests/test_s3_3a_planning.py` — no output, exit 0.

Criterion 25's plausible-fleet 1s audit and delivery are not approved by this review. Planner may take up the D2 dispatch; delivery remains on hold.

## Checker confirmation on Builder rerun handoff

**Criterion 24: PASS confirmed.** In a fresh archive of `7e026e4`, the same focused command passed 37 tests in 2.710s, the selector-regression command passed 2 tests in 0.068s, and discovery completed with 309 tests in 154.493s (`OK`, captured exit 0). Root working-tree, index, implementation, and aggregate `git diff --check` checks passed; the original `test_s3_3a_planning.py` has no diff. The checked commits are limited to the allowed files.

Additional checker-only fixtures confirmed that a set legal by itself is rejected if it breaks a fixed prior row and that a legal alternate set is selected. With competing sets, equal weights favored deployment ID before advisory ID; on one deployment advisory ID broke the tie, and changing the current weight reversed the result. No implementation or test files were changed. Criterion 25 and delivery remain outside this approval.

## Latest independent verification of Builder handoff

**Criterion 24: APPROVED**, unchanged. In a fresh archive of `7e026e4`, the focused, selector-regression, and discovery commands above passed with 37 tests in 2.702s, 2 tests in 0.074s, and 309 tests in 152.131s, respectively. Discovery completed with captured exit 0. The fixed-prior alternate-set and exposure-order spot checks also passed. Working-tree, index, implementation-range, and aggregate whitespace checks passed; the original atomic and invalid-union regression file remains unchanged. No implementation or test edits. D2 has a separate dispatch at `67bdb25`; criterion 25 and delivery are not approved here.
