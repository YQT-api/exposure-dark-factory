# Stage 4C2a independent re-review — APPROVED

Rechecked only criterion 5 at `eca9a6a`. Criteria 1–4 and 6 retain the prior evidence from the review of Builder's retry `5dc879c` and handoff `f9cd77b` against dispatch `c69414e` on the approved 4C1 base `2fefff2`.

1. **Moment data — PASS.** Reproduced the compact release, scan, publication, same-day amendment, backdated flag and plan moments. The flag records request day 5 and keeps `since: 3`. Reset and legacy migration add no moments. The scan fixture transfers and reopens with acceptance order `2, 4, 3` and effective order `2, 3, 4`; a cutoff before the first accepted day above 3 includes only day 2.
2. **Atomic persistence and retries — PASS.** Inspected the single successful `Store.replace` for the domain state, high-water day, replay, moment and snapshot. Exact retries, key reuse and invalid inputs leave export and disk bytes unchanged. The day-9 unknown-release refusal at high-water day 2 writes only its replay entry; its `409` and body bytes survive adding the missing release, reopening and transferring. A fresh day-3 scan at day 4 returns `409 stale_time`.
3. **Format and floors — PASS.** Genuine frozen Stage 3 reset and advisory-free day-4 exports migrate with both new floors at the imported day. The pre-marker Stage 4 fixture retains its amendment, history and replay. Native day-0 and advisory-free day-4 exports transfer with zero floors. Inherited Stage 3 advisory reads supply null amendment and withdrawal days without rewriting the legacy snapshots or cached responses.
4. **History and transfer — PASS for valid documents.** Reproduced the current and day-3 exposure, summary and deployment views of a populated Stage 3 export at day 6, then advanced to day 8, reopened and transferred. The original floors, inherited snapshot prefix, earlier reads and original replay status/body survive. The native fixture preserves its entire export, current and historical reads, and exact retries. The inherited `as_of` lower bound and pre-foundation reopen regressions pass.
5. **Import validation — APPROVED.** Inspected `git show eca9a6a` and traced the import path. `exposure_service/store.py:349–379` compares post-baseline successful replay copies against the expected prefix, checking decoded JSON types recursively before comparing values. Objects ignore key order; arrays preserve element order. Cached status and body still have to match, and inherited replay keys remain outside this check. A mismatch raises `422 validation_failed` before `Store.replace` can change live or on-disk state.

   Ran `cd stage-4 && python3 -m unittest tests.test_s4_c2a_moments -q` once: **11 tests passed in 6.262s (exit 0)**. The HTTP regressions rejected all three cases previously accepted with `204`: changing the day-1 release request copy in a later snapshot from `1` to `true` or `1.0`, or changing the day-4 deployment change request copy's first window from `1` to `true`. Each returned `422 validation_failed` and left the raw export and state-file bytes, day-3 summary, and original release replay unchanged. The positive control accepts reordered keys in the request body and a nested package object (`204`) and replays successfully after reopening. The valid `2, 4, 3` acceptance-order fixture still transfers.

   The prior independent HTTP check also rejected an altered cached success status, a future success key recorded early as a refusal, and a snapshot-only success without changing the export or state-file bytes. **Remaining gap: none for criterion 5.**

6. **Verification and committed handoff — PASS.** Independently ran the dispatched commands from `stage-4` on Python 3.12.3:

   ```sh
   python3 -m unittest tests.test_s4_c2a_moments -q
   python3 -m unittest tests.test_s1e_state_transfer tests.test_s3_3b1_history \
     tests.test_s3_3b3_asof_history tests.test_s3_3b5_deployment_asof \
     tests.test_s3_3c1_import tests.test_s3_3c2_roundtrip \
     tests.test_s4_b1_advisories tests.test_s4_c1_deadlines_history -q
   python3 -m unittest discover -s tests -q
   ```

   Captured exits were 0 for 10 tests in 5.732s, 0 for 128 tests in 65.233s, and 0 for 360 tests in 180.291s (one completed full run), respectively. The unchanged genuine Stage 3 publication/flag byte-replay and 4C1 deadline and backdated-flag regressions passed. The separate HTTP check exited 1 on the three unexpected import acceptances above.

   `git diff --check`, `git diff --cached --check` and the committed Stage 4 whitespace check passed. The retry changes only `RUN.md`, `exposure_service/store.py` and `tests/test_s4_c2a_moments.py` under `stage-4/`. All Builder commits matched the dispatch allowlist, including fixture-only changes, and the handoff documents the storage contract. The Stage 4 worktree and index were clean before this note; unrelated dirty paths were left alone.

The criterion 5 blocker is resolved. Late scan admission, recomputation and `known` reads remain in their dispatched stages.
