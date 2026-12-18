# S3-3B5 Builder handoff — criterion 18 resume

Corrected `state_at`: when reading a day equal to the current state day, it now uses that day's final recorded history snapshot if present, preventing later imported deployment configuration from leaking into the historical view. If current state has no snapshot for that exact day, live imported state remains available. This preserves the later-created deployment's not-found result at day 2 while retaining current-day imports.

## Files changed in this resume
- `stage-3/exposure_service/reads.py`
- `stage-3/HANDOFF-S3-3B5-BUILDER.md`

The deployment-as-of tests were committed separately in `70578ac` and remain in scope; that commit changed only the test file and this handoff.

## Checks run (actual results)
- `cd stage-3 && python3 -m unittest tests.test_s3_3b5_deployment_asof -q` — exit 0; Ran 28 tests in 13.937s; OK.
- `cd stage-3 && python3 -m unittest discover -s tests -q` — launched in background because tool calls time out at 120s; polled to completion. Exit 0 (`/tmp/s3-full.status`); Ran 256 tests in 131.844s; OK.
- `git diff --check` — exit 0.

Criterion 18 coverage: the focused tests exercise validation boundaries, historical criticality/windows, latest scan and `last_scan_day` including no scan, and a deployment present on day 3 but absent on day 2. They assert the historical not-found status/body exactly matches ordinary not-found. Full and focused suites pass in the recorded runs; Checker should independently review the evidence. No approval or closure claimed.
