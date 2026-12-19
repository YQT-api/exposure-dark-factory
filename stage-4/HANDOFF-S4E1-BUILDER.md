# 4E1 Builder handoff — quarter transfer

Implementation: `701728b` adds `tests/test_s4_e1_transfer.py`; `eb78eae` completes the round-trip and continuation test and adds the transfer procedure to [RUN.md](RUN.md#4e1-quarter-transfer-verification). The immediate base is `345abc4`. No runtime or format changes were needed. The verification follow-up changes only this handoff.

## Evidence by criterion

- **17 — Stage 3 upgrade and exact replay.** `TransferTests.test_quarter_transfer` starts with a genuine Stage 2 HTTP export at day 2, advances the imported Stage 3 quarter to day 5, and imports the untouched Stage 3 HTTP export into Stage 4. It checks retained domain state (including a dependency-bearing release, an open exposure and a plan), baseline and inherited snapshots, current and historical reads, null amendment/withdrawal fields, and no new native moments or acceptances from migration. The original Stage 3 publication, scan, plan and durable refusal requests replay with the same status and raw body bytes, including the legacy publication shape.
- **18 — Distinct floors.** The inherited `as_of` floor stays at 2; `scan` and `known` use floor 5. Once Stage 4 reaches day 6, a fresh day-4 scan returns `409 stale_time` even within the ordinary late window; a day-5 scan succeeds without moving the head back or rewriting inherited snapshots. Below-floor reads return `422 validation_failed`, and `known=5` works for valid pre-cutoff `as_of` on exposures and summary. The test rechecks floors and exact legacy replay after reopening and format-2 transfer.
- **19 — Native history, transfer and continuation.** The same quarter adds an amendment, withdrawal, backdated exploit flag, late scan, acceptance and plan. Exposure and summary reads distinguish a corrected `as_of` from the earlier `known` view. The reopened source's unmodified format-2 export is imported into an independent store and compared in full before and after the recipient reopens. Saved reads and legacy/native success and refusal replays match byte for byte without changing the export or disk. A fresh late scan changes a historical view on both stores, and a fresh day-14 plan recommends the same expected `lib` upgrade without applying it. A corrupted acceptance interval is refused with `422 validation_failed`, leaving the recipient export and disk unchanged.
- **22 — Transfer coverage.** The integration test covers the Stage 3 import, inherited floors and Stage 4 round-trip in one HTTP flow; discovery includes the inherited regressions. Fleet timing and live delivery are outside this handoff.

## Verification from `stage-4/`

| Run | Command | Tested revision | Result |
| --- | --- | --- | --- |
| Standalone focused suite | `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e1_transfer -q` | `b214c1d` | `Ran 1 test in 1.755s`; `OK`; exit 0 |
| Saved full discovery | `python3 -m unittest discover -s tests -q` | `eb78eae` | `Ran 399 tests in 194.516s`; `OK`; exit 0 (195s wall) |

The discovery result comes from `output.log` and `result` in `stage-4/.s4e1-discovery.Y8d9wS`. Those artifacts were removed after recording the result. Only the Builder handoff and Checker review were added between `eb78eae` and `b214c1d`; discovery was not rerun for this handoff update.

Checks 1–5 still await independent verification per the [Checker review](REVIEW-S4E1-CHECKER.md). 4E2 remains on hold pending Checker approval.
