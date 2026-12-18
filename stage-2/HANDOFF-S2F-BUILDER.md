# S2F builder handoff — complete Stage 2 state transfer

Implemented Stage 2 export/import validation and migration in `exposure_service/store.py`.

Changes:
- Stage 1-shaped exports are deep-copied and migrated with explicit `plain` ecosystems and release `yanked: false`, while existing idempotency request/response records remain unchanged.
- Stage 2 release identities, ecosystem-specific scans, advisories, exposures, plans, freezes, deployment changes, token history, yanks, and idempotency records are validated before publication.
- Added semantic checks for cross-record references, timestamps, deployment ownership, release identities, plan upgrades, freeze/change shapes, and replay record structure.
- Validation completes before `replace`, so malformed or semantically invalid imports do not alter memory or disk.

Acceptance evidence:
1. Existing Stage 1 import/replay test passes: `test_stage1_import_migrates_records_but_preserves_replay_record`.
2. Existing Stage 2 transfer, yanks, freezes, ecosystem, and all prior tests pass; state is deep-copied on export/import and replay body strings are not normalized.
3. Invalid shape import preserves both state and bytes on disk: `test_import_rejects_wrong_shape_without_changing_disk`; cross-reference and semantic validation occurs before atomic replacement.
4. Full suite passes.

Commands run from repository root:
- `cd stage-2 && python3 -m unittest discover -s tests -v` — PASS, 93 tests, `OK`.
- `cd stage-2 && python3 -m py_compile exposure_service/*.py` — PASS.
- `git diff --check` — PASS (no output).

Files changed:
- `stage-2/exposure_service/store.py`
- `stage-2/HANDOFF-S2F-BUILDER.md`
