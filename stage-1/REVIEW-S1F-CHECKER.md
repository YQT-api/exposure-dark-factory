# S1F checker review

**VERDICT: APPROVED** — Stage 1 delivery criteria 38–40.

I read `stage-1/Dockerfile`, `stage-1/RUN.md`, the builder handoff, and the existing Stage 1 implementation/tests. The only changed delivery files in the working tree are the three files named by the handoff (`Dockerfile`, `RUN.md`, and `REVIEW-S1F-builder.md`); no generated state or temporary files remain.

## Criterion verdicts

1. **PASS — criterion 38 (Dockerfile and run documentation).** The Dockerfile uses `python:3.12-slim`, copies only the service, performs no package/network installation, runs as non-root `exposure`, exposes 8080, honors `PORT`, and persists to `/var/lib/exposure` via `VOLUME` and `STATE_PATH`. `RUN.md` documents exact direct and Docker commands, persistence, decisions for unknown routes/query parameters, and the verification command. Docker itself is unavailable in this environment, so no Docker build/run claim is made.

2. **PASS — criterion 39 (band tests).** Independently reran from `stage-1/`:

   ```
   PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v
   ```

   Result: exit 0, `Ran 42 tests in 23.034s`, `OK`. The suite includes auth/validation/stale-time/idempotency and restart durability, export/import, exposure lifecycle and pagination, summary, planning rules/determinism, and concurrent mutation/plan checks.

3. **PASS — criterion 40 (direct no-Docker verification).** Independently launched the exact module command with a temporary `STATE_PATH`, polled `/health`, reset state, performed an authenticated idempotent release mutation, sent SIGKILL, restarted with the same state path, and replayed the identical request. The script assertions passed; reproduced evidence was `health={"status":"ok"} reset=204 mutation=201 after-kill-restart health={"status":"ok"} replay_status=201 persisted_release=yes`. The environment has no `docker` executable, so Docker was not used.

## Additional checks

```sh
git diff --check
```

passed with no diagnostics. `git status --short` showed only the three handoff files, and no state/temporary artifacts were present under `stage-1`.

This approval is for the Stage 1 delivery criteria and does not claim Docker execution that was not available.
