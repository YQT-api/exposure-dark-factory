# Stage 4C2b2 Builder handoff

The resumed work preserves the pending late-scan implementation and focused
suite. `http.py` keeps scan request validation at the HTTP boundary;
`mutations.py` admits the report, projects its effective state and publishes
one replacement. `RUN.md` documents D7–D9. The only changes to the existing
moment and projection tests are the day-18 clock advances for the stale probes.

1. **Scan cutoff and retry order** (`test_inclusive_window_and_retry_precedence`).
   At fleet day 20 a scan at day 6 succeeds without lowering the fleet day.
   Day 5 gives `stale_time` even with an unknown release, and a non-scan at
   day 19 is stale. The test exercises token, permission, path and body errors
   before replay, then exact success replay and a valid changed request that
   gives `idempotency_key_reuse` after aging out. The retry/error cases make no
   replacement and leave disk bytes intact. First stale and required-state
   refusals add only their replay record.
2. **Effective release eligibility (D7)**
   (`test_releases_must_exist_at_the_effective_moment`). A release present in
   the current catalog but published later gives `unknown_release` at the
   report's day. A previously accepted same-day Wren release is eligible
   despite yanking and an equivalent version spelling; the match does not
   cross ecosystem boundaries. The first refusal leaves current and historical
   reads unchanged and replays the same status and body after aging out.
3. **Current and `as_of` views (D8)**
   (`test_http_views_with_two_late_insertions_and_reordered_import`). Explicit
   deployment, exposure and summary assertions show the day-4 empty scan takes
   effect after the existing same-day change. Days 4–7 have one open exposure
   and risk 180. Day 8 reopens the target at day 8 with `fix_by=15`; the day-10
   amendment changes its deadline to 38 and fleet risk from 540 to 420.
   Earlier reads and the unrelated deployment are preserved. The POST matches
   the current GET bytes and still shows the day-8 scan. After a valid import
   with native snapshots reordered across days, a second late scan at day 3
   takes effect before the first late scan. The day-4 view still uses the first
   scan's stored empty request even though its cached POST shows the vulnerable
   day-8 scan. Criterion 5 also covers a late day-4 report becoming the current
   scan when no later scan exists and fleet day remains 6.
4. **Atomic publication and replay (D9)**
   (`test_atomic_images_and_effective_replay_prefixes` and
   `test_file_replace_failure_leaves_both_images_intact_and_key_can_commit_once`).
   The success spy sees one `Store.replace`. The exact export comparison
   checks one next acceptance moment, an outer/inner day-4 image derived from
   its predecessor, and history days `1, 1, 2, 3, 4, 6, 7`. It checks that
   prior moments, untouched images, and live replay records are preserved,
   and that later images change only the target scan/lifetimes and required
   replay copies. Native success prefixes preserve original statuses, body
   bytes and normalized request types. The inserted image inherits its
   predecessor's refusals; later snapshots keep their own and do not gain a
   live-only refusal. Disk/export agree and reopen and format-2 transfer
   preserve the document and reads. A fault at `os.replace` returns
   `500 storage_error` with live export and disk bytes identical to before;
   retry with the same key commits once, and a second retry only replays.
5. **Plans and cached responses**
   (`test_existing_plan_and_replays_are_immutable_but_fresh_plan_uses_late_scan`).
   The test guards both planning entry points and observes a single mutation
   entry during insertion. The stored day-6 upgrade plan remains in current
   state and its historical image. The prior plan, scan and refusal replay the
   exact original status/body after insertion, restart and transfer. A fresh
   plan returns `[]` after insertion; its pre-insertion control selects the
   expected upgrade.
6. **Legacy floor and transfer**
   (`test_stage3_floor_and_earlier_views_survive_restart_and_transfer`). The
   test imports a genuine frozen Stage 3 format-1 export at day 6 and advances
   to day 10. Fresh day-5 scans still get `stale_time`, while a day-6 scan is
   accepted after the inherited state. A pre-floor success replays its old
   status and body. Baseline, inherited history, earlier reads, original replay
   entries and floors `(scan, known, history) = (6, 6, 0)` are preserved.
   Disk reopen and export/reset/import as format 2 retain the document, current
   and historical read bytes, and replay bytes, and both recheck the floor
   with fresh keys. `known` queries remain 4C3 work.
7. **Verification.** From `stage-4/` with `PYTHONDONTWRITEBYTECODE=1`:

   | Command | Completed output | Exit |
   | --- | --- | --- |
   | `python3 -m unittest tests.test_s4_c2b2_late_scans -q` | `Ran 7 tests in 4.307s` / `OK` | 0 |
   | `python3 -m unittest discover -s tests -q` | `Ran 374 tests in 183.635s` / `OK` | 0 |

   Discovery was launched once on resume and polled to completion. It covers
   the projection, moment, deadline/history and transfer regressions, including
   the genuine Stage 3 byte replay. Temporary verification logs and exit files
   were removed. `git diff --check` and `git diff --cached --check` passed.
   The staged and committed paths were checked against the seven-path allowlist,
   and Stage 4 and the full index were checked clean after commit.

NEXT: checker
