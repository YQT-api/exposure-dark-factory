# Stage 4C3 independent review — APPROVED

Reviewed `3eb6956` and Builder handoff `8ba5606` against the six criteria dispatched at `712d8a9`. Approval covers `known` reads and their focused transfer checks only; acceptance lifecycle, integrated transfer, and scale are not reviewed here.

1. **Query contract and precedence — PASS.** Both routes accept day 0 and inclusive bounds, including 5,000 leading zeros. Missing `as_of` and blank, repeated, malformed, oversized, and out-of-range `known` give `422 validation_failed`. The competing-error tests pin `Invalid limit` and `Invalid cursor` before an invalid `as_of`, and the `as_of` syntax, range, repetition, or history-floor error before an invalid `known`. Deployment reads still reject `known`; summary still ignores unrelated query parameters. The handler authenticates and authorizes before parsing these days.
2. **Acceptance prefix and effective order — PASS.** Reproduced acceptance order `1, 1, 2, 4, 5, 3, 7, 4`; neither the day-99 refusal nor the exact retry adds a moment. At `as_of=4`, cutoff 4 gives opening day 2, cutoffs 5 and 6 give reopening day 4, and cutoff 7 and the unqualified read give no exposure. Summary risk is 450 when open and 0 when closed. The retained day-4 image in full history already shows opening day 4, so simply selecting that image would be wrong. The normalized-report test also distinguishes the empty day-6 request from its cached day-8 deployment body. In `reads.py` the cutoff is selected in acceptance order; stable effective-order pairing and reconciliation rebuild only scans and lifetimes affected by omitted reports. The independent prefix control below covers two affected deployments, same-day order, advisory publication/amendment/withdrawal, and no mutation or planning calls during reads.
3. **Day-read fields and learned exploit dates — PASS.** At day 10 with no request, the retained installed version and `via=["root"]` are used, `fix_by=9`, and the exposure is overdue. With criticality 3 and severity 90, `known=12` yields `exploited=false`, `exploited_open=0`, and risk 1,350; `known=13` includes the day-13 flag with `since=10`, yielding `true`, 1, and 13,500. At day 9 the flag is still false and the deadline is not overdue. The later range, severity, and criticality changes do not leak into day 10. The unqualified day-10 read retains the later-learned version and dependency view; the current read uses day 16 and gives deadline 92 and risk 3,250. The overlay takes exploit knowledge from the last retained effective image or the legacy baseline, not from live advisories when there is a cutoff.
4. **Visibility, filters and pages — PASS.** Ops, alpha and beta see 6, 5 and 1 rows respectively. The rotated alpha token works even at a cutoff before rotation; the old token is `401`, feed exposures and team summary are `403`, and missing/other-team deployment filters are `404`. Ecosystem and deployment filters compose with limit and exclusive tuple cursor. The plain page after `dep/A` contains `dep/Z, edge/A` with `has_more=true` at `known=4`; the full history page instead contains `edge/A, edge/Z` with `has_more=false`. The distinct pages ensure reconstruction precedes pagination.
5. **Legacy boundary, durability and isolation — PASS.** The tests launch frozen Stage 3, import its format-1 export at day 6, reject `known=5` on readable day 5, and retain days 3 and 5 with `known=6` and with plain `as_of`. At day 6 the first native report reopens after the inherited closure; the second day-6 report, accepted after day 8, is excluded at `known=6`. Compared successful and invalid read status/body bytes after disk reopen and format-2 reset/import; native snapshot days can be reversed while preserving same-day order. Read batches call no `Store.replace` and preserve raw export and disk bytes. The independent legacy control below also checks a native flag backdated into inherited history with no native snapshot at the read day.
6. **Verification and scope — PASS.** Independently ran from `stage-4/` on Python 3.12.3 with `PYTHONDONTWRITEBYTECODE=1`:

   | Command/check | Completed result | Exit |
   | --- | --- | --- |
   | `python3 -m unittest tests.test_s4_c3_known_reads -q` | 7 tests in 4.126s — OK | 0 |
   | `python3 -m unittest discover -s tests -q` | 381 tests in 185.119s — OK | 0 |
   | Inline Checker prefix control | 1 test in 2.666s — OK | 0 |
   | Inline Checker legacy control | 1 test in 1.078s — OK | 0 |

   Discovery completed after polling; its temporary files were removed. `git diff --check`, `git diff --cached --check`, and `git diff --check 712d8a9..8ba5606` passed. The exact five Builder paths match the allowlist; `RUN.md` describes the validation, cutoff, and independent floors. Stage 4 and the index were clean before this note. No 4D1, frozen-stage, or unrelated paths were changed in this review.

**Independent controls.** On loopback HTTP, saved the raw unqualified `as_of` responses on both routes for every readable day before advancing from days 0, 6, 8, and 10 (56 responses). The two-deployment history included same-day scans and advisory changes, a high-day refusal, a stored plan, a backdated flag, and late scans after several cutoffs. Both day-3 reports accepted at day 8 rewrote retained images; reports accepted at days 10 and 12 changed additional earlier rows. The final `known` reads matched all saved responses byte-for-byte, before and after reset/import with reversed snapshot days and disk reopen. Patched replacement, mutation and planning entry points were never called during reads; raw export and disk bytes were unchanged.

Separately imported a frozen Stage 3 day-6 export with an unflagged open exposure. Retained a native flag accepted on day 8 with `since=4`, then accepted a day-6 empty report after a day-10 success. At `as_of=6`, risk was 450 at `known=6`, 4,500 at `known=8`, and 0 at `known=10`; at `as_of=3` the flag still did not count. Earlier read bytes matched the observed prefix, and the same checks and day-6 floor passed after format-2 transfer and reopen.

## Reverification at `6d9e148` — approval unchanged

Reran from `stage-4/` on Python 3.12.3 with `PYTHONDONTWRITEBYTECODE=1`.
The tree at this revision differs from `8ba5606` only by this review note.

| Command/check | Completed result | Exit |
| --- | --- | --- |
| `python3 -m unittest tests.test_s4_c3_known_reads -q` | 7 tests in 5.475s — OK | 0 |
| `python3 -m unittest discover -s tests -q` | 381 tests in 217.886s — OK | 0 |
| Inline Checker day-zero prefix control | 1 test in 1.030s — OK | 0 |

The day-zero control captured both routes before advancing to days 3 and
5, then submitted late scans that changed a dependency path and closed
exposures across two deployments. `known=0,1,2` reproduced the saved
day-zero bytes (risk 630). `known=3,4` included the retained day-zero
report and the day-3 flag with `since=0`; risk was 6,300 on days 0–2 and
4,500 on day 3, when criticality changed. `known=5` matched the full
history, including closure at day 1. The high-day refusal and exact retry
left the moment sequence unchanged. All comparisons held after a
format-2 reset/import with native snapshot days reversed and disk reopen.
Reads called no replacement, mutation, or planning entry point and left
export and disk bytes unchanged.

Removed this rerun's temporary files. Working-tree and index diff checks
and the Builder commit-range diff check passed. Stage 4 and the index
were clean before this update. This update changes only the Checker note.
