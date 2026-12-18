# Stage 2A builder handoff

## Numbered acceptance criteria and evidence
1. **SPEC-2 criterion 1 / 2 / 3 (ecosystem normalization):** `migrate_stage1` adds `plain` to legacy releases, advisories, and scan package entries; `validate_state` then enforces explicit ecosystem fields. Evidence: `test_stage1_import_migrates_records_but_preserves_replay_record` and the existing Stage 2 suite pass.
2. **SPEC-2 criterion 152 (Stage 1 state import):** a genuine Stage 1-shaped document (legacy release plus Stage 1-shaped idempotency replay record) imports successfully. Evidence: `test_stage1_import_migrates_records_but_preserves_replay_record` passes and asserts the migrated release.
3. **SPEC-2 criterion 153 (lossless retry records / replay):** migration leaves the idempotency record unchanged and the original request replays its original response. Evidence: the regression test compares `store.state["idempotency"]` with the legacy input and asserts `(201, {"release": ...})` on retry.
4. **Stage 2 state transfer validation / atomicity:** malformed import remains rejected without state or disk changes, and Stage 2 round-trip replay remains stable. Evidence: `test_import_rejects_wrong_shape_without_changing_disk` and `test_round_trip_captures_state_and_idempotency_replays` pass.

## Changes
- Added automated genuine Stage 1 import/replay regression coverage in `stage-2/tests/test_s1e_state_transfer.py`.
- Added compatibility matching for preserved Stage 1 idempotency request bodies in `stage-2/exposure_service/mutations.py`; this permits normalized `plain` retry requests to replay legacy records without rewriting them.

## Verification
- `PYTHONPATH=stage-2 python3 -m unittest discover -s stage-2/tests -q` -> `Ran 46 tests ... OK`
- `git diff --check` -> exit 0
- `PYTHONPATH=stage-2 python3 -m py_compile stage-2/exposure_service/*.py` -> exit 0

Ready for checker re-review.
