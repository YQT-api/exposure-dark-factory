# S3-3C2A Builder handoff — criterion 21

Implemented the bounded C2A regression only; C2B/full export round-trip was not attempted. No production code required modification: the existing import foundation in `exposure_service/store.py` establishes `history_floor` and snapshots an imported Stage-2 document, while `reads.state_at` enforces the bound.

## Evidence

- `cd stage-3 && python3 -m unittest tests.test_s3_3c2_roundtrip -v` — exit 0; 26 tests passed in 14.130s. The new test launches the unchanged Stage-2 service through `CompatibilityTests`, writes a day-5 release, fetches and inspects its actual export (`day == 5`), imports it into Stage 3, checks `as_of=4` refusal and `as_of=5` validity on both `/exposures` and `/summary`, closes the Stage-3 server and constructs a fresh Store/Server from the same persisted path, then repeats the checks. The refusal body is checked exactly as `error.code=validation_failed` with the established message.
- `cd stage-3 && python3 -m unittest tests.test_s3_3c1_import -q; echo EXIT:$?` — exit 0; 1 test passed in 0.670s; `EXIT:0`.
- Exact suite command run in background because it exceeds the tool's 120-second foreground timeout: `cd stage-3 && (python3 -m unittest discover -s tests -q > /tmp/s3-c2a-suite.log 2>&1; echo $? > /tmp/s3-c2a-suite.exit) </dev/null >/dev/null 2>&1 &`. Polled `/tmp/s3-c2a-suite.exit` to completion: exit 0; log reports 283 tests in 147.315s, `OK`.
- `git diff --check` — exit 0.

## Files and commit

Builder-owned changes: `stage-3/tests/test_s3_3c2_roundtrip.py` and this handoff. No approved foundation changes. Commit: pending at time of writing.

Unrelated working-tree changes preserved: modified `stage-3/REVIEW-S3-3C1-CHECKER.md`, untracked `stage-3/HANDOFF-S3-3C2-PLANNER.md`, and untracked `stage-3/HANDOFF-S3-3C2-RESUME-PLANNER.md`. They are not included in the Builder commit.

C2A evidence is submitted for Checker verification; this handoff does not claim approval. C2B remains undispatched and untested.
