# Review S3-3B3 coverage follow-up

**Verdict: approved.** Reviewed commit `7f71604`. Changed paths in the commit are the builder handoff and `stage-3/tests/test_s3_3b3_coverage.py`; no implementation files changed. The existing checker note was untracked and left untouched. Reproduced checks:

- `cd stage-3 && python3 -m unittest tests.test_s3_3b3_coverage -q` — 28 tests, OK.
- `cd stage-3 && python3 -m unittest discover -s tests -q` — 202 tests, OK.
- `git diff --check` and `git show --check HEAD` — clean.

Criterion verdicts:

- **14 — approved:** `test_restart_reconstructs_historical_as_of_response` records the `as_of=4` HTTP response, shuts down and closes the HTTP service, reopens `Store` at the same persisted path, starts a new server, and checks exact response equality. The focused test suite passes.
- **15 — approved:** `test_historical_version_and_via_change_after_state_changes` records distinct historical snapshots: as of day 4 the exposure has version `1.0.0` and `via=["app"]`; after release and scan changes, as of day 6 it has version `2.0.0` and `via=["pkg"]`. Both expected tuples and their inequality are asserted. The focused test suite passes.

Full-suite evidence is reproduced. The initial combined invocation hit the command timeout, so I reran focused and full suites separately; both completed successfully. The only untracked path is the checker-owned review note.