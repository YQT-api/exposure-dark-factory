# S3-3B4 builder handoff

## Changes
- `stage-3/exposure_service/reads.py`: choose the last accepted snapshot for the requested day, so multiple mutations on that day are represented at end of day (rather than the first snapshot).
- `stage-3/tests/test_s3_3b4_historical_reads.py`: day-9 summary test now advances the clock with a distinct `clock` release instead of duplicating the existing `pkg`/`1.0.0` release. Historical summary expectations remain unchanged.

## Commands and results
1. `cd stage-3 && python3 -m unittest tests.test_s3_3b4_historical_reads -q` — PASS: `Ran 26 tests in 13.559s` / `OK`.
2. `cd stage-3 && python3 -m unittest discover -s tests -q` — timed out (120-second tool limit); no completion output.
3. Repeated full-suite command with the same 120-second limit — timed out; no completion output.

The focused suite verifies criterion 16 historical summary day/counts/risk and criterion 17 historical exposure filtering, ecosystem, pagination, and cursor assertions. Full-suite result remains unverified due to the timeout. Changes remain uncommitted.

## Full-suite completion update
The reported background full-suite run completed successfully: **228 tests in 120.313s, OK, exit 0**. Running in the background and polling avoided the tool's 120-second command limit. The earlier foreground full-suite timeout attempts above remain recorded as historical evidence; they are superseded by this completed run.
