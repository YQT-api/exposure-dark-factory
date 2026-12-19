# Stage 4C3 Builder handoff

Implementation `3eb6956` on dispatch `712d8a9`. `http.py` validates
read days; `reads.py` selects the acceptance prefix and reconstructs the
historical scan and lifetime data before filtering and serialization.
`tests/test_s4_c3_known_reads.py` exercises both routes over HTTP. `RUN.md`
documents the query, cutoff and import floors.

1. **Query contract and precedence.** Tests cover day zero, inclusive
   bounds, thousands of leading zeros, and blank, repeated, malformed,
   oversized, missing-`as_of`, and out-of-range input. Competing errors
   assert `Invalid limit` or `Invalid cursor` before bad `as_of`, and the
   `as_of` syntax, range, repetition or history-floor error before bad
   `known`. Deployment reads still reject `known`; summary still ignores
   unrelated query parameters.
2. **Acceptance prefix and effective order.** At `as_of=4`, `known=4`
   yields an opening at 2; `known=5` and `6` give a reopen at 4; `known=7`
   and the unqualified read are closed. Summary risk is 450 when open and
   zero when closed. The full-history image for the original day-4 scan
   already has opening day 4, which filtering snapshots alone would expose
   at `known=4`. The day-99 refusal and exact retry add no moments. A
   separate control rebuilds across a retained, empty day-6 report whose
   cached POST body shows a vulnerable day-8 scan.
3. **Day-read fields and exploit knowledge.** At day 10 (no request),
   the historical scan and dependency path, severity 90, criticality 3,
   and deadline 9 apply. `known=12` gives `exploited=false`,
   `exploited_open=0`, risk 1,350; the day-13 flag with `since=10` changes
   these to `true`, 1 and 13,500. Later range, severity and criticality
   changes affect their own days. The unqualified day-10 read includes the
   later-learned version and `via`; the current read uses day 16 and the
   newer deadline and weight.
4. **Visibility, filters and pages.** Ops, alpha and beta see six, five
   and one row, respectively, using current credentials. The old token
   gets 401; team summary and feed exposures get 403. Missing and
   other-team deployment filters get 404. The plain page after `dep/A`
   returns `dep/Z, edge/A` with `has_more=true` at `known=4`; the
   unqualified history gives `edge/A, edge/Z` with `has_more=false`.
   Deployment and ecosystem filters and exclusive tuple cursors are tested.
5. **Legacy floor, transfer and isolation.** A frozen Stage 3 process
   exports at day 6 with readable day-3 and day-5 history. `known=5` is
   refused, `known=6` retains the earlier reads and inherited flag, and
   plain `as_of` still reaches those days. At `as_of=6`, the first native
   day-6 scan reopens after the inherited closure; the second day-6 scan
   arrives after a day-8 success and is excluded at `known=6`. Disk reopen
   and format-2 reset/import preserve response bytes for native late-scan
   and legacy histories, including an import with native snapshot days
   reversed and ties kept in order. Valid and invalid reads call no
   replacement and leave raw export and state-file bytes identical.
6. **Verification.** From `stage-4/` on Python 3.12.3 with
   `PYTHONDONTWRITEBYTECODE=1`:

   | Command | Completed result | Exit |
   | --- | --- | --- |
   | `python3 -m unittest tests.test_s4_c3_known_reads -q` | `Ran 7 tests in 4.043s` / `OK` | 0 |
   | `python3 -m unittest discover -s tests -q` | `Ran 381 tests in 185.787s` / `OK` | 0 |

   Discovery was launched once and polled to completion. The temporary
   log and exit file were removed. `git diff --check` and
   `git diff --cached --check` passed. The committed paths were checked
   against the allowlist, and Stage 4 and the index were checked clean
   after the commits. No 4D1 work was started.

## Current-checkout rerun (`b8ef13d`)

The implementation and six-criterion evidence above are already committed
at `3eb6956` and `8ba5606`. Planner closed 4C3 at `18903cc`; this rerun
records the result on the later checkout without changing service or test
files. The full-suite count includes 4D1 and 4D2.

From `stage-4/` on Python 3.12.3 with `PYTHONDONTWRITEBYTECODE=1`:

| Command | Completed result | Exit |
| --- | --- | --- |
| `python3 -m unittest tests.test_s4_c3_known_reads -q` | `Ran 7 tests in 5.393s` / `OK` | 0 |
| `python3 -m unittest discover -s tests -q` | `Ran 398 tests in 232.242s` / `OK` | 0 |

Discovery ran once and was polled to completion. Temporary logs and state
files were removed. Working-tree, index and `712d8a9..8ba5606` diff checks
passed. The original 4C3 commit range matches the five-path allowlist;
this update changes only the Builder handoff.

NEXT: checker
