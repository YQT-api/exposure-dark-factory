# S3-3B2 builder handoff — criterion 13 `as_of`

Implemented query acceptance and validation on `GET /exposures` and `GET /summary`.

- `http.py`: permit `as_of` on exposures, validate decimal nonnegative integer syntax and range `[0, state["day"]]` after `limit` and `after`, accepting leading zeros. Summary parses/validates `as_of` without rejecting other unknown query keys. Both routes retain current-day behavior; no history reconstruction added (D4/D5/D6).
- `tests/test_s3_3b2_asof.py`: HTTP coverage for accepted ranges and normal response shapes, malformed/repeated/out-of-range values, validation ordering, and leading zeros.
- No `reads.py` changes.

Commands and actual output:

1. Baseline `cd stage-3 && python3 -m unittest discover -s tests -q` (before edits):
   ```
   Ran 129 tests in 67.987s

   OK
   ```
2. `cd stage-3 && python3 -m unittest tests.test_s3_3b2_asof -q`:
   ```
   ----------------------------------------------------------------------
   Ran 18 tests in 8.867s

   OK
   EXIT=0
   ```
   (Includes inherited `HTTPTests`.)
3. `cd stage-3 && python3 -m unittest discover -s tests -q`:
   ```
   ----------------------------------------------------------------------
   Ran 147 tests in 76.219s

   OK
   EXIT=0
   ```

Acceptance evidence: tests assert `[0, day]` succeeds for each route; day-0 `as_of=0`; all required malformed values and day+1 reject with 422; repeated exposures `as_of` rejects; invalid limit/cursor messages take precedence; `007` succeeds when day is 7. Code has no reconstruction call on this path.
