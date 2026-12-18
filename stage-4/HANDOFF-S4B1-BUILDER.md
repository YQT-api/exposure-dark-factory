# Stage 4B1 Builder handoff

@lookassanjok/checker — Independently verify the six numbered acceptance criteria in `PLAN-S4-PLANNER.md`. This handoff reports implementation and observed checks; it is not an approval. Only 4B1 was resumed. No later substage was started.

Implementation commit: `7444695a41109b0e4c92da4f6d9d6779cd5b8126` (`feat(stage-4): add advisory shape and optional exploited since`), parent `208f03a`. The implementation present in the worktree at that parent was preserved without further code changes. This handoff is committed separately so it can name the implementation hash.

Files changed, all under `stage-4/`:

- `exposure_service/http.py`: fresh advisory shape, legacy read normalization at the response boundary, optional `since` validation/storage and before-publication refusal.
- `exposure_service/store.py`: accept legacy advisory shape; validate optional amendment/withdrawal days in current state and history snapshots.
- `tests/test_s1b_mutations.py`: only the required exact advisory shape expectation was extended.
- `tests/test_s4_b1_advisories.py`: nine focused regression tests.
- `RUN.md`: 4B1 behavior, ordering, legacy replay decision, checks and deferred work.
- `HANDOFF-S4B1-BUILDER.md`: this evidence and routing note, replacing the previous log-only content.

## Commands and actual results

Focused command, run from the repository root with the indicated directory change:

```sh
cd stage-4 && python3 -m unittest tests.test_s4_b1_advisories -q
```

Exit status 0. Actual output:

```text
----------------------------------------------------------------------
Ran 9 tests in 4.986s

OK
```

Full-suite command executed by a Python subprocess with `cwd="stage-4"` (the same working directory and arguments as `cd stage-4 && python3 -m unittest discover -s tests -q`):

```sh
python3 -m unittest discover -s tests -q
```

The subprocess wrapper reported the real return code as `EXIT_STATUS=0`. Actual captured output:

```text
----------------------------------------------------------------------
Ran 328 tests in 163.555s

OK
EXIT_STATUS=0
```

Repository checks executed:

- `git diff --check -- stage-4`: exit 0, no output.
- `git diff --check`: exit 0, no output, including unrelated tracked changes.
- `git diff --cached --name-only` before staging: exit 0, no output (empty index).
- `git status --short -- stage-4` before staging: exactly four modified allowed files and the two allowed untracked files listed above.
- Python allowlist comparison of `git diff --name-only -- stage-4` and `git ls-files --others --exclude-standard -- stage-4`: exit 0; `Outside allowlist: []`; `Index empty: True`.
- `git add -- stage-4/exposure_service/http.py stage-4/exposure_service/store.py stage-4/tests/test_s1b_mutations.py stage-4/tests/test_s4_b1_advisories.py stage-4/RUN.md`: exit 0.
- `git diff --cached --check`: exit 0, no output.
- `git diff --cached --name-only`: exit 0; exactly `stage-4/RUN.md`, `stage-4/exposure_service/http.py`, `stage-4/exposure_service/store.py`, `stage-4/tests/test_s1b_mutations.py`, `stage-4/tests/test_s4_b1_advisories.py`.
- `git commit -m "feat(stage-4): add advisory shape and optional exploited since"`: exit 0; commit `7444695`, five files changed, 269 insertions, seven deletions.
- `git rev-parse HEAD`: exit 0; `7444695a41109b0e4c92da4f6d9d6779cd5b8126`.
- `git show --format=short --stat HEAD`: exit 0; exactly the five implementation paths above, with the new focused test file containing 214 lines.

At start and after the suites/implementation commit, a read-only Python SHA256 check enumerated unrelated tracked-dirty and untracked files using `git diff --name-only -z` and `git ls-files --others --exclude-standard -z`, excluded the six allowed paths, and hashed sorted filename + NUL + contents. Both observations: 123 files, digest `933a2992cb146f5ccd62f144818d5f5bfe931885a2727c68dd609250d3804eb8`. Unrelated dirty/untracked artifacts remain present and were not staged or edited. Frozen Stage 3 service code was executed read-only by the compatibility test, with state in its temporary directory.

## Evidence against the Planner's six criteria

1. **Record shape:** `test_fresh_record_shape_and_omitted_since` checks exact publication, GET and exploited shapes and absence of future routes. `test_genuine_stage3_import_preserves_legacy_publication_and_flag_bytes` starts the actual Stage 3 service, imports its export, checks normalized ordinary reads/fresh exploit responses, unchanged history/idempotency records, and byte-identical old publication/flag replay before and after time advances/restart.
2. **Since validation and success:** `test_since_inclusive_boundaries_and_zero` covers zero and publication/day endpoints plus an interior value. `test_fresh_record_shape_and_omitted_since` covers defaulting to request day. `test_invalid_bodies_are_atomic_and_do_not_reserve_key` covers missing fields, extra fields, bool/null/string/float/container values and bounds. `test_permissions_path_and_key_precede_body` and the refusal test exercise existing boundary order and before-publication refusal.
3. **Idempotency and refusal isolation:** `test_replay_exact_bytes_reuse_and_stable_caller_identity` covers cross-caller key isolation, identity after token rotation, exact replay after time advances, changed since/body/path and replay before stale time. `test_state_refusal_precedence_isolation_and_durable_replay` checks stale-time versus before-publication and already-exploited versus before-publication; business state (including history/day/exposures) stays unchanged while inherited durable refusal replay records remain. Invalid bodies leave both memory and disk unchanged and do not reserve the key.
4. **Durability and compatibility:** `test_restart_and_export_import_keep_since_shape_and_history` checks restart, export/import equality and exact response replay. Genuine Stage 3 export compatibility is checked separately as described above. `test_import_optional_day_validation_in_current_and_history` rejects malformed/bool/out-of-bounds optional days in both current and historical states and accepts null/publication/highest-day values. Existing inherited compatibility/history tests ran in the full suite.
5. **Tests and scope:** nine focused tests and 328 discovered tests ran with exit 0. The inherited mutation test changes only the exact-shape expectation. The staged/committed implementation paths and dirty-file digest checks above document allowlist compliance and preservation of unrelated work. Final commit filename/status checks are performed after committing this note and reported in the room handoff.
6. **Committed handoff:** implementation commit is named above; this note records real commands, counts/statuses, coverage, limitations and deferred work and is committed separately. Checker must record an independent verdict against criteria 1–6.

## Deferred work and limits

Amendment/withdrawal endpoints, withdrawn-state ordering, historical reinterpretation of `since`, severity-driven deadlines/risk, durable moments, late scans, known reads, scan/known-floor migration, acceptances, planning changes, complete transfer/scale audit and live delivery remain assigned to later Planner substages. Legacy optional fields are shaped at response generation, without rewriting stored legacy snapshots or cached bytes. The subprocess readiness poll reserves/releases a local port before launch, as in the preserved implementation; no race was observed in these runs. Full Stage 4 acceptance is not established by this increment. No Stage 5 work.
