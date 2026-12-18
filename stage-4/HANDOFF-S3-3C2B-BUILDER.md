# S3-3C2B Builder handoff — criterion 22

Implemented a focused round-trip regression, preserving existing C2A coverage. The test begins with populated Stage-3 observable state, then models an imported Stage-2 document by removing Stage-3 history metadata and importing it. The expected floor is asserted as the document's highest recorded day (4). It adds a release with `requires`, a later scan and exploitation event, and verifies a second fresh-service import/export retains all collections, metadata and history. It compares historical exposures and summary before/after, checks `as_of` below the floor is refused and at the floor remains valid. No production changes were needed; tested implementation already preserves the state document and history in `Store.import_state`.

## Evidence

- `cd stage-3 && python3 -m unittest tests.test_s3_3c2_roundtrip -v` — initial attempt failed because the first test version used a locally initialized floor of 0. This revealed the test did not satisfy imported-floor coverage. Corrected to use a Stage-2-shaped imported document; no assertions were weakened. The final focused run: `cd stage-3 && python3 -m unittest tests.test_s3_3c2_roundtrip -q` — exit 0, 33 tests, 19.091s, `OK`.
- Full suite command: `cd stage-3 && python3 -m unittest discover -s tests -q`, run in background and polled to actual completion — exit 0, 290 tests in 151.749s, `OK`.
- `git diff --check` — exit 0.

## Commit and files

Commit `d96ce78 test(stage-3): verify full export import roundtrip`; committed only `stage-3/tests/test_s3_3c2_roundtrip.py`. No production files changed.

Unrelated working tree changes preserved and not included: modified `stage-3/REVIEW-S3-3C1-CHECKER.md`; untracked `stage-3/HANDOFF-S3-3C2-PLANNER.md`, `stage-3/HANDOFF-S3-3C2-RESUME-PLANNER.md`, and `stage-3/REVIEW-S3-3C2A-CHECKER.md`.

Evidence submitted for Checker review; this handoff does not claim approval.
