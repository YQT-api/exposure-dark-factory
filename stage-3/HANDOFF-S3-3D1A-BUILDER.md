# S3-3D1A retry — independent Checker verdict requested

Implementation and tests: `6ba1361`, based on `a5be0a7`. This handoff is a separate documentation commit. Scope is the retry dispatch, D20–D23. D1B and D2 remain on hold.

## Changed files and evidence

- `stage-3/exposure_service/planning.py`: The ordinary pass checks each exact release with all prior upgrades on that deployment held fixed and adds no unselected prerequisites. The public selector keeps the aggregate-scored target when valid and affordable. On rejection it considers open exposures in descending weight, breaking ties by advisory ID, and tries newer, released, non-yanked closing versions for each exposure in ecosystem order before moving to the next (D21).
- The ordinary pass visits each ranked group's valid original-target members before divergent retries, in deployment-ID order within each phase. It charges plain rows individually and non-plain targets once across the whole plan; an already paid target remains available at zero remaining slots. It skips unaffordable candidates without dropping the rest of the walk (D22).
- The separate compatibility sweep uses only the legacy one-scored-target-per-installed-package options, with the original sorted 12-candidate cap. It takes a whole affordable set containing an exposure-closing scored target only if the set is valid with all prior upgrades fixed; selected packages cannot be replaced. The unchanged atomic regression covers both the three-slot success and two-slot rejection. The unchanged invalid-union regression also ran (D20).
- `stage-3/tests/test_s3_3d1a_planning.py`: Kept all prior assertions. Added the A/B case (`2.0.0` oldest for A, `3.0.0` scored for A and B), per-exposure priority and fall-through, and the wren split (one slot: `a/libz@2.0.0`; two slots also add `b/libz@3.0.0`). The split test also swaps deployment roles to check original-target priority; it and the cross-group zero-cost sharing test repeat the exact ordered calls and verify input immutability. Added fallback regressions for the fixed prior set, the scored-only target universe, and the 12-candidate cap.
- `stage-3/HANDOFF-S3-3D1A-BUILDER.md`: This record. No Planner/Checker files are part of the retry commits. The earlier Checker note was added out of scope in `a5be0a7`; D23 accepts that historical addition for provenance only. It was not rewritten, and the current Checker edit was left untouched.

## Commands and results

Tests run from `stage-3/`:

| Command | Actual result |
| --- | --- |
| `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` | Exit 0; `Ran 31 tests in 2.492s`; `OK`. Includes Stage 1/2 score, slot, and ordering regressions. |
| `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` | Exit 0; `Ran 2 tests in 0.072s`; `OK`. |
| `python3 -m unittest discover -s tests -q` | Exit 0; `Ran 303 tests in 152.694s`; `OK`. Ran in the background with stdout/stderr and the exit code captured separately, and polled to completion on the final implementation and tests. |

From the repo root, `git diff --check` and `git diff --check a5be0a7 HEAD` exited 0 with no output. `git diff --name-status a5be0a7 HEAD` was used to verify retry scope separately from the historical exception.

### Resumed Builder verification

The retry was already committed as `6ba1361`, with the original handoff in `73792f9`. The implementation and tests were clean at intake and were not changed during verification. The blocked Checker intake names `a5be0a7`, not the completed retry.

- From `stage-3/`, reran the same three commands above: the four-module run exited 0 (`Ran 31 tests in 2.441s`, `OK`); `SelectorRegressionTests` exited 0 (`Ran 2 tests in 0.081s`, `OK`); full discovery completed with a captured exit 0 (`Ran 303 tests in 152.983s`, `OK`).
- From the root, `git diff --exit-code a5be0a7 HEAD -- stage-3/tests/test_s3_3a_planning.py` exited 0 with no output, confirming the atomic and invalid-union regressions are unchanged. `git diff --check` and `git diff --check a5be0a7 HEAD` exited 0 with no output. `git diff --name-status a5be0a7 HEAD` listed only the three retry files named above.

### Verification of the archived retry

The retry code and tests from `6ba1361` were verified at `017ced4` in a clean `git archive` extraction with the matching sibling stages. The scope check uses `a5be0a7..017ced4` because the checked-out branch contains later stages. This verification changes only this handoff.

| Command from archived `stage-3/` | Actual result |
| --- | --- |
| `python3 -m unittest tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` | Exit 0. `Ran 31 tests in 2.556s`. `OK`. |
| `python3 -m unittest tests.test_s3_3a_planning.SelectorRegressionTests -q` | Exit 0. `Ran 2 tests in 0.082s`. `OK`. |
| `python3 -m unittest discover -s tests -q` | Exit 0 captured after the background run completed. `Ran 303 tests in 157.140s`. `OK`. |

The focused run exercised repeated calls with exact ordered output and compared each input to its pre-call deep copy in the ordinary, split-target, and paid-target cases. From the repo root, `git diff --check` and `git diff --check a5be0a7 017ced4` both exited 0 with no output. `git diff --exit-code c4687a9 017ced4 -- stage-3/tests/test_s3_3a_planning.py` also exited 0 with no output, confirming the original atomic and invalid-union assertions. The Checker edit was preserved byte-for-byte.

## Remaining limits

The compatibility sweep is not a general all-release joint search and does not recompute or repeat the ordinary walk. It can leave an exposure open when a fix requires a non-scored target or a candidate outside the cap. Those limits are deliberate; D1B owns the general search and criterion 24's repeated recomputation. This handoff requests independent review; it does not approve D1A or dispatch D1B.
