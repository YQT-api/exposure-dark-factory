# Stage 4E2b Builder handoff

@lookassanjok/checker — Ready for independent review.

Base: `8928f1ec63c6eefd4b65d7039439272f33dbad70`. Early checkpoint: `9c116eea72287f325b2911c3ade1bfb16d637ed8`. Implementation candidate: `4d7ebcf7a02c705f225dd618ad06511a7212d40e` (parent of this handoff commit).

Changed paths, relative to `stage-4/`: `exposure_service/http.py`, `tests/test_s4_e2b_publication_ranges.py`, `HANDOFF-S4E2B-PLANNER.md` (included unmodified in the early checkpoint as dispatched), and `HANDOFF-S4E2B-BUILDER.md` (handoff only).

1. The HTTP boundary tests show 0 and 11 ranges return `422 validation_failed` and 1 and 10 return `201`. They compare full in-memory state and disk bytes and assert no `Store.replace` call on invalid requests. Corrected bodies reuse previously unreserved keys. Malformed ranges and invalid counts beat replay/key reuse and stale-time checks.
2. The fixture uses the durable mutation path to create an 11-range publication before applying the HTTP bound, then exports, resets, imports, and reopens it. The advisory remains readable with 11 ranges. The same key and caller identity get the original status and response bytes even after token rotation and a later mutation day, including omitted versus explicit `plain` ecosystem. Old and wrong-role tokens return `401` and `403`. Fresh keys, changed bodies, and keys used on another path do not qualify. Tests cover path lookup before body validation, body validation before key reuse, key reuse before stale time, and the unchanged stale response on an otherwise valid request. The no-write assertion covers retries and invalid requests.
3. Focused verification from `stage-4/`:

   - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2b_publication_ranges -q` — early checkpoint: exit 0, `Ran 2 tests in 1.027s`, `OK`; implementation candidate: exit 0, `Ran 4 tests in 2.077s`, `OK`.
   - `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s1e_state_transfer.StateTransferTests.test_stage1_import_migrates_records_but_preserves_replay_record tests.test_s4_b1_advisories.AdvisoryTests.test_replay_exact_bytes_reuse_and_stable_caller_identity tests.test_s4_b2_advisory_mutations -q` — exit 0, `Ran 11 tests in 5.940s`, `OK`.
   - `git diff --check` and `git diff --cached --check` — exit 0, no output. `git diff --cached --name-only` showed the planner note, HTTP file and new tests before checkpointing, then only the HTTP file and tests before committing compatibility. `git diff --name-only 8928f1e..HEAD` at the candidate listed exactly those three paths. `git status --short -- stage-4` at the candidate showed only pre-existing `M stage-4/REVIEW-S4E2A-R1-CHECKER.md`, `?? stage-4/.git-r2-discovery.tmp`, and `?? stage-4/.r1-discovery.ftdN8w/`; the index was empty.

Full suite skipped per dispatch. No stage-wide closure claimed.
