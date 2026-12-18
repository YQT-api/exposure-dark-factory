# S2H builder handoff

Commit: `aba21bec7f3fe28ed0d0d7e9f2275e865f7281da`

Files changed:
- `stage-2/tests/test_dashboard.py` — stdlib unittest dashboard contract coverage.
- `stage-2/REVIEW-S2G-CHECKER.md` — committed prior checker review.

## Criteria 30–32 evidence

- Criterion 30: `GET /dashboard` is public, returns 200 HTML, and the existing route test verifies inline-only resources and required controls/options.
- Criterion 31: tests cover summary contract values/testids, exposure ordering/values and generated row/field testids, state precedence, auth success/failure, stale clearing including wrong-token-after-success source contract, refresh/filter preservation, and all ecosystem filters.
- Criterion 32 direct service run, using temporary `STATE_PATH` and port 18767:
  - launch: `PORT=18767 STATE_PATH="$tmp/state.json" python3 -m exposure_service`;
  - health: `GET /health` returned 200;
  - reset: `POST /_test/reset` returned 204;
  - ecosystem flow: release 201, advisory 201, scan 200, yielding the plain exposure;
  - dashboard fetch: `GET /dashboard` returned 200;
  - exposure fetch: `GET /exposures?limit=50` returned 200;
  - SIGKILL/restart: killed the process, relaunched with the same state path, and health returned 200;
  - persistence replay: repeated the identical release with the same idempotency key and received 201 replay.

Commands and results:
- `cd stage-2 && python3 -m unittest tests.test_dashboard -q` — 15 tests, OK.
- `cd stage-2 && python3 -m unittest discover -s tests -q` — 108 tests, OK.
- Direct-service script above — all asserted statuses passed.

No dashboard implementation or RUN documentation changes were needed.
