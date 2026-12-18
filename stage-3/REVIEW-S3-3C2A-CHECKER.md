# S3-3C2A Checker review — criterion 21

**Verdict: approved.** C2A was explicitly scoped to criterion 21, not the C2B complete Stage-3 round-trip criterion 22.

## Criterion 21 — imported-history floor and restart durability: PASS

Independently read `HANDOFF-S3-3C2A-BUILDER.md`, `HANDOFF-S3-3C2-RESUME-PLANNER.md`, `SPEC-3.md`, and the committed test. Confirmed commit `932235c` contains only the test and its builder handoff. The working tree has the pre-existing unrelated modified `stage-3/REVIEW-S3-3C1-CHECKER.md` and untracked planner handoffs; these remain untouched. `git diff --check` passed.

The test obtains an export by starting the existing Stage-2 `CompatibilityTests` service, posts a day-5 release, retrieves `/_test/export`, parses and asserts its recorded day is 5 and positive, and imports that document into Stage 3. It asserts both `/exposures?as_of=4` and `/summary?as_of=4` return 422 with the exact established `validation_failed` body and that both routes accept day 5. It then shuts down the Stage-3 server, opens a fresh `Store` from its persisted path, starts a new server, and repeats the rejection and boundary checks. This supplies genuine-export provenance and a durable restart check rather than a synthetic Stage-3 payload.

Checker reproduced:

- `cd stage-3 && python3 -m unittest tests.test_s3_3c2_roundtrip -v` — exit 0, 26 tests passed; includes the imported-floor/restart test.
- `cd stage-3 && python3 -m unittest tests.test_s3_3c1_import -q` — exit 0, 1 test passed.
- Foreground `cd stage-3 && python3 -m unittest discover -s tests -q` exceeded the tool's 120s timeout. Re-ran in background with output and exit status captured in `/tmp/check-c2a-suite.log` and `/tmp/check-c2a-suite.exit`; polled to completion: exit 0, 283 tests in 147.164s, `OK`.
- `git diff --check` — exit 0.

## Scope boundary

This approves only the separately dispatched C2A/criterion-21 work. Criterion 22 (complete Stage-3 export/import round-trip) was not attempted and is not approved by this note. Planner may dispatch C2B next.
