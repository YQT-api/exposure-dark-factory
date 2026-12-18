# 4C1 Builder handoff

Implementation `4d67478` follows Planner dispatch `dd8b4fa` on the 4B2 base approved in `adb2f0d`. The six criteria below are for independent review. [Planner dispatch](PLAN-S4-PLANNER.md)

`exposure_service/exposures.py` derives `fix_by` from the existing opening and the supplied severity revision. Reconciliation saves the revised deadline for matching pairs and creates a new opening when a closed pair becomes exposed again. `exposure_service/reads.py` uses the inherited end-of-day snapshot and applies currently known exploit dates to the detached historical view (D5). `exposure_service/planning.py` refreshes amended lifetimes in its scoring index, including lifetimes imported with their opening deadline. Unamended lifetimes use their supplied deadline, preserving the inherited standalone selector fixtures. The focused tests are in `tests/test_s4_c1_deadlines_history.py`, and `RUN.md` describes the increment and its verification commands.

## Verification

Run from `stage-4` with Python 3.12.3. Each command exited 0. The full suite ran in the background and its supervisor recorded the subprocess exit status after completion.

```text
$ python3 -m unittest tests.test_s4_c1_deadlines_history -q
----------------------------------------------------------------------
Ran 13 tests in 7.509s

OK

$ python3 -m unittest tests.test_s4_b1_advisories tests.test_s4_b2_advisory_mutations -q
----------------------------------------------------------------------
Ran 18 tests in 9.838s

OK

$ python3 -m unittest discover -s tests -q
----------------------------------------------------------------------
Ran 350 tests in 175.823s

OK
```

At implementation commit `4d67478`, `git diff --check`, `git diff --cached --check` and `git diff --check dd8b4fa..4d67478` exited 0 with no output. `git status --short -- stage-4` and `git diff --cached --name-only` were empty. `git diff --exit-code dd8b4fa..4d67478 -- stage-4/tests/test_s4_b1_advisories.py` exited 0 with no output. The 123 dirty paths outside Stage 4 had the same path-and-content SHA256 at entry and after the implementation commit (`eece259e950dd17dcc7fcbf41b94398de716a5110a53b3587f6db5dd04f5d45f`).

`git diff-tree --no-commit-id --name-only -r 4d67478` listed these five paths. This evidence file is the sixth allowed path.

```text
stage-4/RUN.md
stage-4/exposure_service/exposures.py
stage-4/exposure_service/planning.py
stage-4/exposure_service/reads.py
stage-4/tests/test_s4_c1_deadlines_history.py
```

## Evidence by criterion

1. **Dynamic deadlines and current risk.** The band test exercises 0, 39, 40, 69, 70, 89, 90 and 100 in ascending and descending order. It checks an unrelated exposure on a second deployment as well as the unchanged opening after a ranges-only amendment and a scan. The exact-deadline test checks that an exposure due on day 9 becomes overdue on day 10, then a same-day downgrade moves it out of overdue and a raise puts it back. Their exposure assertions include openings, deadlines and flags, and their summary assertions include every count and the exact risk. The access and pagination test compares the whole export and state-file bytes before and after current and historical reads.
2. **Historical severity and moments.** The historical ranges test compares days before, on and between amendments. Same-day narrowing and widening reopen the exposure on day 4, scans close and reopen it again on days 8 and 9, and withdrawal closes it on day 10. History retains the earlier exposure and the severity in force on each queried day. The scan/publication ordering test reads the same day around both orders and verifies the final day-4 state after five accepted events. Tests also cover historical deployment versions and last-scan days, team and ops access, deployment and ecosystem filters, and cursor pagination.
3. **Backdated exploitation.** The day-10 flag with `since=4` turns day 4's risk from 450 to 4,500 and day 6's from 350 to 3,500. Day 3 remains unexploited, the day-8 closure still applies, and the day-4 exposure remains visible after withdrawal. The historical test verifies the pre-existing snapshots against a copy made before the flag. A separate omitted-`since` flag shows day 10 unexploited and day 11 exploited, with the past state still readable after withdrawal.
4. **Planning.** With one slot and daily windows, A originally scores 2,250,000 on day 10. Lowering its severity to 60 moves its deadline from 9 to 92 and gives it 300,000 on day 11 against B's 445,000. A would score 1,500,000 if its old deadline still applied. The horizon fixture compares the same day-9 input under daily and weekly windows. A's day-9 score of 450,000 trails C's 500,000. Across days 9–15, A's six overdue days raise its total to 13,950,000 against C's 3,500,000. The exploit flag boundary and new-exposure opening on the plan day affect the selected package in separate fixtures. A backdated flag changes the new plan on day 14, and the stored day-11 plan replays with the original status and bytes. The inherited suite exercises slot grouping, eligibility, dependencies, tie-breaks, closure and withdrawal exclusion.
5. **Durability and compatibility.** An endpoint-generated fixture includes amendments, close/reopen, withdrawal and a backdated flag. A disk reopen and a reset/import each preserve current and six historical days of exposure and summary responses, along with the complete export before the next mutation. Both transfers produce the same new day-12 plan in a two-candidate fixture and replay exact status/body bytes for amendment, flag, withdrawal, plan and a durable `withdrawn` refusal. The inherited-deadline fixture imports a 4B2-style stale deadline and verifies revision-based reads and plan selection without changing the exported history. The genuine Stage 3 byte-replay regression ran in both the combined and full suites and matches the dispatch version.
6. **Verification and handoff.** The three required suites completed with the counts above. The implementation paths match the dispatch and this note holds the committed evidence. Checker owns the verdict.

## Later substages

4C2 covers durable effective days and acceptance order, legacy scan and `known` floors, and late scans. 4C3 covers the `known` read cutoff. Risk acceptances and their planning effects follow in 4D. Full transfer, scale and direct-service delivery checks follow in the scheduled delivery substages.
