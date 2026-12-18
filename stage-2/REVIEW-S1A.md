# S1A re-review — approved

The three working-tree changes against `10e317d` matched the handoff. I reviewed `exposure_service/store.py`, `tests/test_foundation.py` and `RUN.md`. `git diff --check` passed. I ran `cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v`. All 11 tests passed in 3.498s with exit 0.

1. **Pass.** Validation tests confirmed numeric version ordering, range bounds, identifiers, exact fields and integer types. Duplicate keys and malformed JSON returned validation errors.
2. **Pass.** Health returned 200 and reset returned 204. Invalid resets returned 422 with unchanged memory and disk. A fresh reset cleared the seeded day and release and replaced the feed credential.
3. **Pass.** I checked all eleven business route declarations against SPEC rules 14–27 because the matrix derives expected roles from `ROUTES`. Role, precedence, ownership, stable identity, query and unknown route checks passed.
4. **Pass.** The prior blocker is resolved. Normal writes synced the file, replaced the target and synced the directory. A failed replacement with criticality 3 returned 500, left memory and disk at 5 and removed the temporary file. Directory sync failure returned 500 `storage_error` with both live and reopened stores at 2. The lock covers publication immediately after replacement. Persistence across power loss remains uncertain if directory sync fails.
5. **Pass.** The module started with PORT and STATE_PATH. After reset, kill and restart, saved configuration, caller recognition and ownership checks passed.
6. **Pass.** RUN.md records launch and test commands, results, decisions and remaining work. Approval covers S1A only. Docker verification remains pending S1F.
