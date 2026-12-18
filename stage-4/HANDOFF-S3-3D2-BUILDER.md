# S3-3D2 Builder handoff — criterion 25

@checker — please independently review and rerun this evidence. Criterion 24 is already closed; this is not an approval of criterion 25. Delivery criteria 26–28 remain on hold.

- Production/test baseline: `7e026e4`; dispatch: `67bdb25`.
- Audit runner and before-tuning measurement point: `33fa93a` (service code identical to `7e026e4`). Tuning and deterministic tests: `fc428e4`. This handoff adds documentation only.
- Builder changes: `exposure_service/planning.py`, `tests/s3_3d2_audit.py`, `tests/test_s3_3d2_audit.py`, `tests/test_s3_3d1a_planning.py` (existing private-helper test passes the new checker argument; assertion unchanged), and this note. No changes to HTTP, persistence, history or other stages. Unrelated worktree edits were left alone.

## Reproduce the audit

Run `python3 -m tests.s3_3d2_audit --samples 5` from `stage-3/`, with no concurrent test run. Use the same command at `33fa93a` and `fc428e4` for the before/after comparison; the runner is byte-identical at those commits. This opt-in runner uses only the stdlib and the service. It returns 1 if any HTTP sample reaches 1.000 s and prints all samples. It creates temporary stores under the current directory by default (`--directory` can select another filesystem).

The timer starts before the client sends an ops-authenticated `POST /plans` to a loopback server and stops after the complete response body is read. Each sample starts a new server on an ephemeral port with a new persisted store, the same day-0 fixture, no plans or idempotency records, and a new key. The fresh 201 path includes auth/routing, selection, mutation copies, plan and idempotency recording, history append, serialization, file and directory `fsync`, atomic replacement and response transfer. Setup and assertions are outside the timing window. The audit reloads disk state to check the plan, one idempotency entry, and the appended history snapshot. The selector is timed separately on equivalent input and checked for immutability after each invocation. The runner checks the complete ordered expected rows and identical plan bodies on repetitions, slot use, rule 3 and the exact unresolved exposures. The focused tests additionally instrument the fallback path and confirm that the mixed follower comes from an ordinary restart, not fallback.

| Workload | Deployments × installed/deployment | Releases / advisories / open exposures | Slots available / used | Rows | State bytes, before → after | Response body bytes |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | 50 × 30 | 35 / 5 / 250 | 4 / 4 | 200 | 265217 → 475054 | 17641 |
| Stalled | 24 × 20 | 34 / 1 / 24 | 11 / 0 | 0 | 82979 → 124905 | 43 |
| Mixed | 24 × 20 | 25 / 4 / 96 | 4 / 3 | 72 | 95495 → 170065 | 6065 |

All deployments are eligible. Each fixture has one baseline history snapshot and two after the request. These are synthetic wren records with fleet-wide target sharing. Ordinary buys four shared service fixes and leaves a fifth open on each deploy. Stalled has four gateway closing releases and ten distinct helper targets; every subset is affordable, but the last helper needs an unavailable runtime upgrade. Mixed requires an app/helper pair; the follower cannot be added singly against the initial state and its aggregate-scored `3.0.0` ordinary target is accepted after the pair; a runtime-blocked exposure remains per deploy.

## All timings (seconds)

CPython 3.12.3, Linux 7.0.0-57-generic x86_64, AMD EPYC 9D25 host with four logical CPUs visible to the process, local repo filesystem reported as btrfs (`df -T` / `stat -f`). No persistence or history stubs. These are local serial samples, not a bound for larger fixtures, longer histories, concurrent traffic or different storage; they do not establish power-loss behavior.

| Code | Workload / clock | Five samples (run order) | Min / median / max |
|---|---|---|---|
| Before | ordinary selector | 0.077770, 0.079724, 0.072177, 0.074157, 0.073918 | 0.072177 / 0.074157 / 0.079724 |
| Before | ordinary HTTP | 0.256433, 0.149675, 0.198334, 0.137660, 0.180374 | 0.137660 / 0.180374 / 0.256433 |
| Before | stalled selector | 21.925244, 21.420378, 20.984328, 22.304934, 21.098383 | 20.984328 / 21.420378 / 22.304934 |
| Before | stalled HTTP | 22.067017, 21.376191, 21.504148, 21.561199, 21.426744 | 21.376191 / 21.504148 / 22.067017 |
| Before | mixed selector | 1.021973, 1.114738, 1.097446, 1.069226, 1.026564 | 1.021973 / 1.069226 / 1.114738 |
| Before | mixed HTTP | 1.060704, 1.124842, 1.078197, 1.067258, 1.068621 | 1.060704 / 1.068621 / 1.124842 |
| After | ordinary selector | 0.011064, 0.010779, 0.010832, 0.010988, 0.012023 | 0.010779 / 0.010988 / 0.012023 |
| After | ordinary HTTP | 0.071224, 0.074337, 0.069189, 0.072798, 0.077046 | 0.069189 / 0.072798 / 0.077046 |
| After | stalled selector | 0.440759, 0.443933, 0.447933, 0.439901, 0.483174 | 0.439901 / 0.443933 / 0.483174 |
| After | stalled HTTP | 0.493739, 0.502532, 0.482101, 0.481781, 0.492827 | 0.481781 / 0.492827 / 0.502532 |
| After | mixed selector | 0.023880, 0.023462, 0.026795, 0.039327, 0.024522 | 0.023462 / 0.024522 / 0.039327 |
| After | mixed HTTP | 0.064107, 0.087768, 0.078130, 0.060248, 0.060145 | 0.060145 / 0.064107 / 0.087768 |

Before: exit 1; all requests returned 201 and passed output checks, but all five stalled and all five mixed HTTP samples exceeded the threshold. After: exit 0; all 15 HTTP samples below 1.000 s (slowest 0.502532 s). No HTTP samples removed.

## Selection equivalence and deterministic work

Rule 3 checks exactly the outgoing edges of changed releases against post-plan versions, plus incoming edges from unchanged installed releases into changed packages. Other edges were ignored by the old check as well. A changed parent uses its new outgoing edges rather than any indexed old ones. Missing required packages still fail; release lookup still uses the first equivalent catalog match via `release_for`. Indexes and version/range caches belong to one selector invocation and do not mutate state. Within a joint set, the distinct-package check makes slot keys distinct, so summing unpaid-row costs gives the same result as set difference against paid keys (including plain deployment-scoped keys). Paid targets remain eligible at full budget. The exposure order, ordinary walks/retries, fixed prior rows, cardinality order, tie-breaks and four-closing/ten-helper frontier are unchanged. There is no time cutoff.

Let `K` be the number of eligible installed deployment/ecosystem/package keys and `E` the eligible exposure entries. Each round that restarts accepts ≥1 previously unchosen key, so there are at most `K+1` ordinary walks and at most `E*(K+1)` fallback exposure entries scanned (including skips of fixed keys). Each visited exposure can enumerate at most `4 * 2**10 = 4096` target/helper sets before filtering. A miss only exhausts the bounded frontier; it is not proof of infeasibility.

Outside enumeration: preparation reads catalog/advisories/lifetimes and eligible scans, builds and scores per-package release options, then sorts exposure and joint-option lists. Ordinary walks regroup/rank active members and may loop over per-package exposures and retry-release lists. Fallback derives and sorts closing releases and can scan the deployment's full option list before capping. Rule 3 builds an installed/reverse-edge graph once per visited deployment; release cache misses retain the linear catalog lookup and comparison misses run the normal range check. Each candidate still builds its changed-row map (including prior rows) and inspects applicable outgoing/incoming edges. HTTP adds copying, serialization, response size and durable I/O costs that scale with state/history, independent of the subset cap.

`test_stalled_frontier_work_is_bounded` counts one fallback call, 4,096 yielded combinations and 4,096 rule-3 calls per deployment (98,304 each across the fleet); the 11-slot fixture leaves no candidates discarded for price or duplicate packages. Across the selector it checks 34 catalog lookups and at most four actual range comparisons in the shared catalog. This is a work regression, not a wall-clock assertion; the existing frontier and behavior regressions remain in place.

## Test and scope evidence

Run from `stage-3/`:

- `python3 -m unittest tests.test_s3_3d2_audit -q` — 2 tests in 1.657 s, OK, exit 0.
- `python3 -m unittest tests.test_s3_3d1b_planning tests.test_s3_3d1a_planning tests.test_s1d_planning tests.test_s2c_slot_plans tests.test_s3_3a_planning -q` — 37 tests in 2.459 s, OK, exit 0.
- `python3 -m unittest discover -s tests -q` — 311 tests in 154.345 s, OK, captured exit 0.

From repo root: `git diff --check`, `git diff --check 7e026e4..HEAD`, and `git diff --check 67bdb25..HEAD` clean; `git diff --name-status 67bdb25..HEAD` and review of the committed diff show only the five allowed Builder paths. `git diff --exit-code 7e026e4..33fa93a -- stage-3/exposure_service` and `git diff --exit-code 33fa93a..fc428e4 -- stage-3/tests/s3_3d2_audit.py` both clean.
