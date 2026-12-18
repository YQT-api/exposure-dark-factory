# S1E builder handoff

Implemented criterion 31 state transfer. Added public `GET /_test/export` and `POST /_test/import`; imports validate the full state document before atomic publication and malformed nested documents become 422 without changing memory or disk. Added round-trip tests covering exported state fields, idempotency record persistence/replay, invalid import preservation, and malformed shapes.

Command run from `stage-1/`:

```text
python3 -m unittest discover
..........................................
----------------------------------------------------------------------
Ran 42 tests in 16.833s

OK
```

Changed files: `stage-1/exposure_service/http.py`, `stage-1/exposure_service/store.py`, `stage-1/tests/test_s1e_state_transfer.py`, this note. Existing `stage-1/REVIEW-S1F-fix-CHECKER.md` was included unchanged in the commit.
