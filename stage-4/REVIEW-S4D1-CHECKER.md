# 4D1 checker review — APPROVED

Reviewed `e6c77b9490935398ed988c3d20dbe542861f2bf5` against SPEC-4 criteria **12–14 only**. `stage-4/` and the index were clean before review, and the candidate diff passed `git diff --check`. The builder handoff was context; the verdict is based on source inspection and the checker runs below.

## 12 — PASS: admission, replay and durability

- `exposure_service/http.py` authorizes the route for team and ops before checking the 1–200-character key and exact four-field body. Both IDs use the shared identifier syntax; `day` and `until` are nonnegative integers, not booleans, with `until >= day`. The freeze precedent is followed and documented in `RUN.md`: token → role → key/body validation → replay or reuse → stale time → deployment visibility → open pair. The focused cases pin down `401` for a bad token, `403` for feed/scanner, `422` for malformed input even with a missing deployment or used key, and `409 stale_time` for a fresh stale request with a missing deployment. At a current day, missing and other-team deployments give `404 not_found` before checking exposure; visible deployments with unknown or closed pairs give `409 not_exposed`.
- `mutations.py` keys replay by caller identity, not token. The same key succeeds independently for two teams and ops. The tests verify byte-identical success and refusal replays after token rotation and changes to time/eligibility, and `409 idempotency_key_reuse` for a different valid body or path. The first stale/state refusal writes only its replay record; auth/validation/reuse failures and exact retries do not write.
- The `201` response contains only the interval fields under `acceptance`, with `from` equal to the request day. `test_pair_is_saved_atomically_with_moment_and_replay` verifies that the interval, moment, snapshot and replay bytes are published in one replacement, including on the day the pair opens; the clock advances to `day`, not `until`. An injected `os.replace` failure leaves both live export and disk unchanged, and a retry creates one interval. Reopening the store and exporting/resetting/importing retain the intervals and exact success/refusal replays even when a late scan removes the exposure from its original admission image.

## 13 — PASS: inclusive maximum in the selected view

`exposure_service/reads.py` uses live state for current reads and the selected snapshot for `as_of`, reconstructing scans within the retained prefix for `known`. Acceptances cannot be backdated, so no acceptance beyond that cutoff can cover the read day. `exposures.py` computes the per-pair maximum over `from <= day <= until` and emits `null` when no interval covers the day.

In `test_inclusive_overlaps_exact_summary_and_dashboard_states`, `[12,18]` remains the maximum after `[13,14]` is appended. `accepted_until` is `null` on day 11, `18` on day 12 and at the day-18 endpoint, and `null` on day 19. The checks include current reads, `as_of` dates with no mutation on that date, `known` cutoffs, and filtered/paginated rows for unaffected pairs. The late-scan case distinguishes `as_of=4&known=4` (open with end 10) from `as_of=4&known=6` (closed) and shows coverage on the reopened pair.

## 14 — PASS: overdue, risk, counts and dashboard

The exposure serializer forces `overdue=false` while covered without moving `fix_by` or changing exploitation, version or `via`. Summary counts open and exploited-open rows before excluding covered rows from overdue and weight. The overlap fixture gives `open_exposures=4` and `exploited_open=2` both on day 13 (`overdue=2`, `risk=9900`, only uncovered rows contribute) and day 19 after expiry (`overdue=4`, `risk=34650`). The HTTP rows and served dashboard mapping agree: accepted exploited rows show `exploited`, accepted unexploited rows show `open`, and an uncovered unexploited overdue row still shows `overdue`. No dashboard code changed.

## Checker runs

Each requested command ran once from `stage-4/`. Discovery was launched once in the background and polled to completion; its exit code is the recorded Python exit status.

| Command | Tests | Exit | Result |
| --- | ---: | ---: | --- |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_d1_acceptances -q` | 8 | 0 | OK (4.822s) |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q` | 389 | 0 | OK (190.746s) |

An additional loopback HTTP probe exited 0. On a day-0 exploited pair, accepting `[0,0]` returned `accepted_until: 0` and reduced risk from 2700 to 0 without changing either open count; advancing to day 1 restored risk to 2700. After a late empty day-0 scan, `as_of=0&known=0` still showed the accepted row and `as_of=0&known=1` did not. A stale retry returned the original `201` bytes without changing disk bytes, and reopening the file reproduced the live state.

## Independent recheck of `e6c77b9`

The named candidate was already approved in `2da9bb0` and the shared branch had moved on. I rechecked the exact candidate from a temporary `git archive` extraction, including the frozen stages used by the import tests. The candidate diff contains the 11 authorized Stage 4 files plus the Builder handoff. The inherited test edits only account for the new exposure field; no frozen stage or root path changed. `git diff --check e6c77b9^ e6c77b9` and `git diff --cached --check` both passed.

| Command (from the candidate's `stage-4/`, Python 3.12.3) | Result |
| --- | --- |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_d1_acceptances -q` | 8 tests, 7.015s, exit 0 |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q` | 389 tests, 244.256s, exit 0 |

Discovery was launched once in the background and polled to its recorded exit status. I also ran a separate loopback HTTP probe with two deployments and one day-0 exploited advisory:

- **12 — PASS.** An invalid interval for a missing deployment returned `422 validation_failed` without a write. A team and ops each saved an interval using the same key. After rotating the team's token and reopening the disk store, the old token returned `401`; the new token replayed the original `201` bytes and rejected a different valid `until` with `409 idempotency_key_reuse`. Neither wrote to disk. The focused run also reproduced the freeze-consistent stale-time/ownership/open-pair ordering and atomic save failure/retry behavior.
- **13 — PASS.** The later `[9,10]` interval did not supersede `[8,12]`: `accepted_until` was `12` on day 12 and `null` on day 13. After recording a late empty day-8 scan on day 13, the accepted row remained visible at `as_of=9&known=12` but was absent at `as_of=9&known=13`. A late day-10 scan reopened the pair with `opened_day: 10` and `accepted_until: 12` on that historical day. Disk reopen reproduced the selected views byte for byte.
- **14 — PASS.** In that probe, risk went from `22500` to `9000` under coverage and back to `22500` at expiry; overdue went `2 → 1 → 2`, while both open counts stayed at two. The focused run confirmed the unchanged dashboard mapping: accepted exploited rows show `exploited`, and accepted unexploited rows show `open`.

4D1 remains **APPROVED** for SPEC-4 criteria 12–14. This recheck makes no ruling on later gates.
