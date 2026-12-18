# S1F builder handoff

Files changed:
- `stage-1/Dockerfile` — offline standard-library-only Python 3.12 slim image, non-root `exposure` user, writable persistent `/var/lib/exposure` volume, `$PORT`/`$STATE_PATH`, and `python3 -m exposure_service` entrypoint.
- `stage-1/RUN.md` — exact launch, Docker, persistence, health, planner-decision, scope, and verification documentation.
- `stage-1/REVIEW-S1F-builder.md` — this evidence note.

No Stage 1 source defect was found, so no source or test changes were made.

Commands and actual results:

```sh
cd stage-1 && PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v
```

Exit 0. `Ran 42 tests in 24.009s` / `OK`.

```sh
git diff --check
```

Exit 0; no diagnostics.

Direct module launch/restart persistence check (temporary state path):

```text
health=200 reset=204 mutation=201
after-kill-restart health=200 replay_status=201 persisted_release=yes
```

The check used `PORT=18765 STATE_PATH=<temporary path> python3 -m exposure_service`, performed health, reset, authenticated release mutation with an idempotency key, sent `kill -9`, restarted with the same path, and repeated the request to verify the persisted original 201 replay. Temporary state/log files were removed.

Docker was not run; no Docker verification is claimed. The Dockerfile is offline at build time once the base image is locally available and performs no dependency downloads.

Acceptance evidence: Dockerfile and RUN documentation satisfy criteria 1–2; the 42-test discovery run satisfies criterion 3; direct output proves criterion 4; the approved S1A–S1E implementation and 42-test suite cover criterion 5; `git diff --check` and clean generated-file inspection satisfy criterion 6.
