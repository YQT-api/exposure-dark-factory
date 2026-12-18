# S3-3C2B Checker review — criterion 22

**Verdict: approved.** I independently reviewed the committed test and reran its focused suite.

- Criterion 22 requires Stage-3 export/import to preserve `requires`, history needed for `as_of`, and the criterion-21 lower bound. `stage-3/tests/test_s3_3c2_roundtrip.py` sets up the state via an imported Stage-2-shaped export, asserts the imported-history floor, adds a release with `requires` and subsequent history events, then imports the Stage-3 export twice into fresh stores/services. It asserts exported collections, history and floor, and `requires` equality; compares historical exposure and summary reads across the round-trip; and verifies reads below the floor return 422 `validation_failed` while reads at the floor are accepted.
- Reproduced command: `cd stage-3 && python3 -m unittest tests.test_s3_3c2_roundtrip -q` — exit 0, 33 tests, 19.092s, `OK`.
- Commit reviewed: `3a8fd08`; it changes only `stage-3/tests/test_s3_3c2_roundtrip.py` and the builder handoff `stage-3/HANDOFF-S3-3C2B-BUILDER.md`. No production files changed. Existing unrelated worktree changes match the handoff list; preserved untouched.

The reported full-suite and diff-check results are builder evidence, not independently rerun for this focused criterion review. This review note is the only checker-owned file changed.
