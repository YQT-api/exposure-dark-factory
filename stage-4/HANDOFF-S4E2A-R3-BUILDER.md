# Stage 4E2a-R3 — Builder verification handoff

For @checker: SPEC-4 criterion 20 evidence for independent review. The approved R2 candidate is `4bd6375600dc1834b0529fb6e759d5537e32cdd9`; the tested current candidate and parent of this verification-only handoff is `dd3599a72212f6f5f1b05e47a51a459b691f23eb`. The intervening runtime/test changes are the 4E2b `exposure_service/http.py` change and `tests/test_s4_e2b_publication_ranges.py` addition. `git diff --exit-code 4bd6375 HEAD -- stage-4/tests/s4_e2_scale.py stage-4/tests/test_s4_e2_scale.py stage-4/tests/test_s4_e2_plan_copy.py` was silent, and the worktree had no changes to runtime or tests. The initial clean-worktree guard (`git diff --exit-code`) returned 1 on pre-existing unrelated tracked edits and stopped before running the gate. The checks below ran with those files and pre-existing untracked artifacts left alone.

## 1. Unchanged durable scale gate

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5` — exit 0. Each fresh copy returned HTTP 201 with a 14,803-byte response:

| Sample | Durable HTTP (s) | Selector (s) |
|---|---:|---:|
| fresh-1 | 0.508942 | 0.097098 |
| fresh-2 | 0.520976 | 0.096418 |
| fresh-3 | 0.553937 | 0.259280 |
| fresh-4 | 0.508845 | 0.245292 |
| fresh-5 | 0.592973 | 0.102416 |
| Min / median / max | 0.508845 / 0.520976 / 0.592973 | 0.096418 / 0.102416 / 0.259280 |

All five durable HTTP measurements were strictly below 1.000 s. Python 3.12.3, Linux-7.0.0-58-generic-x86_64-with-glibc2.39, AMD EPYC 9D25 126-Core Processor; four logical CPUs reported, affinity `[0, 1, 2, 3]` restricted to `[0, 1]`. `MemTotal=8189768 kB`, process `RLIMIT_AS=3221225472` bytes; the runner reported `None` for cgroup `cpu.max` and `memory.max`. Fixture directory `/tmp/s4e2a-9py0m7dr` was tmpfs, 4096-byte blocks, 536866816 available bytes.

Fleet at day 179: 20 teams, 300 deployments with 30 installed packages each, 100 package pairs with 30 releases each (3,000 total), 600 advisories; 318 open exposures, one accepted, 317 uncovered, 180 eligible deployments, all 180 with closable uncovered exposures. Both the native moment and snapshot distributions had one per day at 0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, 172 and two at 179. The plan contained 180 ordered rows and used one of two slots. Each successful plan advanced moments and snapshots from 16 to 17; the first sample reported state size 18,872,298 → 20,012,883 bytes.

The serial loopback timer covers the request through full response read, including the normal persistence path; fixture construction, store copy, startup, reopen/replay and the separately measured selector control are outside the HTTP interval. Two-core affinity and an address-space limit are process caps, not proof of identical judge hardware or contention. Tmpfs measures the normal write/sync/replace path on this filesystem, not physical disk latency or power-loss survival. Five samples do not establish concurrent throughput or tail latency.

## 2. Existing behavior and durability controls

- The gate checked exact ordered rows and shared slot accounting, combined requirements, and exact fresh HTTP status/body equality across all five stores. Removing acceptance restored the eligible accepted-risk upgrade in the control; removing the blocking release requirement restored the rule-3 candidate in its control.
- Native scans and a late correction changed the historical view while the pinned `known` read stayed byte-identical. Each fresh plan preserved prior moments/snapshots, appended the expected native moment, snapshot and idempotency entry, and replayed byte-identical status/body after reopening the store, with unchanged reopened state and file size.
- The focused suite checked ownership and same-day plan behavior against the full-copy control, late-scan isolation, exact exports and replays across reopen/import. Injected replacement failure preserved the old file, live state and free key; retry committed once. Injected directory sync failure after real file sync and replacement preserved the published plan and exact replay through reopen. These are fault-injection and reopen checks, not a power-loss test.

## 3. Regression output

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q` — exit 0: `Ran 5 tests in 27.797s`, `OK`.

`cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q` — the first attempt hit the tool's 120 s timeout; no unittest count or exit status was returned. The same command completed in a detached retry: `Ran 409 tests in 227.736s`, `OK`, `DISCOVERY_EXIT=0`. Exact wrapper (the owned handoff path was used for transient output, then overwritten with this note):

```sh
cd stage-4 && (nohup sh -c 'PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q; rc=$?; printf "DISCOVERY_EXIT=%s\n" "$rc"; exit "$rc"' </dev/null >HANDOFF-S4E2A-R3-BUILDER.md 2>&1 & printf 'discovery_job=%s\n' "$!")
```

## 4. Scope and Git checks

`git diff --check`, `git diff --cached --check` and `git diff --check 4bd6375..dd3599a` returned 0, without whitespace diagnostics. Commit procedure: `git add -- stage-4/HANDOFF-S4E2A-R3-BUILDER.md`, rerun both working and staged whitespace checks, verify the staged path list with `git diff --cached --name-only`, commit that path only, and confirm the committed path list with `git diff-tree --no-commit-id --name-only -r HEAD`. Exact committed path list to verify:

```text
stage-4/HANDOFF-S4E2A-R3-BUILDER.md
```

Criterion 20 closeout remains Checker's decision. 4E2c remains blocked pending that decision.
