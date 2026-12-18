

## S3-3B3 checker follow-up (criteria 14+15)

Addressed the checker findings without implementation changes. Extended
`stage-3/tests/test_s3_3b3_coverage.py` with:

- `test_restart_reconstructs_historical_as_of_response`, which stops the HTTP
  service, reopens the same persisted Store path, starts a new Server, and
  asserts the historical `as_of=4` response is identical.
- `test_historical_version_and_via_change_after_state_changes`, which records
  an exposure at day 4 with version/via `1.0.0`/`["app"]`, changes the scanned
  versions and dependency graph, then asserts day 6 reconstructs
  `2.0.0`/`["pkg"]` and differs from the earlier result.

Files changed: `stage-3/tests/test_s3_3b3_coverage.py`, this handoff. No
implementation files changed. The pre-existing untracked checker review note
was not modified.

Commands and actual output:

- `cd stage-3 && python3 -m unittest tests.test_s3_3b3_coverage -q` ->
  `Ran 28 tests in 15.071s`, `OK`.
- `cd stage-3 && python3 -m unittest discover -s tests -q` ->
  `Ran 202 tests in 107.994s`, `OK`.
- `git diff --check` -> exit 0, no output.

Acceptance evidence: criterion 14 now has an explicit service restart using
the persisted state path plus the existing Store export/import round trip;
criterion 15 now has distinct historical version and `via` values before and
after subsequent release/scan/dependency state changes. Checker must verify
these additions and decide the criteria verdict.
