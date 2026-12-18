# S3-3D1B — criterion 24, ready for independent review

Implementation and tests: `e692958`, based on dispatch `170a582`. This handoff is a separate documentation commit. D2 (criterion 25) and delivery remain on hold.

## Files and acceptance evidence

- `stage-3/exposure_service/planning.py`: Finishes each ordinary walk using the D1A scored-original-before-divergent-retry phases, then ranks remaining group members afresh if any row was added. The original request data is unchanged; accepted packages are excluded from subsequent proposals and their fixed rows are included in every rule-3 check for their deployment. A stalled walk tries exposures by current weight descending, then deployment ID and advisory ID. The first affordable legal closing set is accepted in full, and the next pass is ordinary again. Termination follows because each restart adds at least one previously unchosen package.
- `stage-3/tests/test_s3_3d1a_planning.py`: Only the two tests pinning the transitional universe/cap changed. Their original fixtures now cover exact selection of an unexposed helper at a non-scored release, combined rule 3, rejection with one slot, and success/miss at the tenth/eleventh helper target. The D1A fixed-prior, oldest-vs-scored, split-slot, and paid-sharing regressions stayed intact.
- `stage-3/tests/test_s3_3d1b_planning.py`: Covers skipping a higher-priority unclosable exposure, exposure order beating scored-group order under competing budget, minimizing added rows before stable row-order tie-breaking, the fourth/fifth closing-target boundary, and joint selection with both targets already paid and zero free slots. The ordinary-restart test forbids fallback and distinguishes the newly legal scored target from the oldest target. The joint-restart test also distinguishes scored from oldest selection and checks ordered repeatability, input equality, and termination with an unresolved exposure and a spare slot.
- `stage-3/HANDOFF-S3-3D1B-BUILDER.md`: This record. `stage-3/tests/test_s3_3a_planning.py` is unchanged, including the three-slot/two-slot atomic and invalid-union regressions. Unrelated working-tree changes were left untouched.

## Search bound and limitations

For each exposure, use up to four closing release targets and ten helper release targets after excluding fixed packages and individually unaffordable rows. Both lists are capped in plan row order (deployment ID, package, ecosystem, version text). Options are newer, released by the requested day, non-yanked, and from installed packages; helpers are from the same ecosystem because requirements do not cross ecosystems. The search considers at most `4 * 2**10 = 4096` combinations per exposure per stalled walk, in increasing added-row count. It rejects duplicate-package rows and checks total additional distinct-slot cost and combined rule 3 with all prior rows. Equal-size feasible sets are compared by their sorted rows. A capped miss moves on to the next exposure; it does not prove infeasibility outside the bound. The plausible-fleet 1s audit and any tuning are deferred to D2.

## Verification

Run from `stage-3/` on the implementation and tests committed as `e692958`:

| Command | Actual output/result |
| --- | --- |
| `python3 -m unittest tests.test_s3_3d1b_planning tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` | Exit 0; `Ran 37 tests in 2.729s`; `OK`. |
| `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` | Exit 0; `Ran 2 tests in 0.112s`; `OK`. |
| `python3 -m unittest discover -s tests -q` | Captured exit 0; `Ran 309 tests in 154.010s`; `OK`. Run in the background with separate output and exit files and polled to completion. |

From the repo root, `git diff --check`, `git diff --cached --check`, and `git diff --check 170a582 e692958` exited 0 with no output. `git diff --exit-code 170a582 e692958 -- stage-3/tests/test_s3_3a_planning.py` exited 0 with no output. `git diff --name-status 170a582 e692958` listed only the implementation and two test files above.

Independent Checker verdict requested; no approval claimed.
