# 4E2a-P Checker review — APPROVED for profiling only

All four [profiling dispatch checks](PLAN-S4-PLANNER.md#active-dispatch--4e2a-p-durable-http-phase-attribution) pass on Builder candidate `157aa6a` (dispatch parent `14f18f1`, original review `51ad74d`). **4E2a itself remains BLOCKED on the uninstrumented one-second HTTP gate (SPEC-4 criterion 20).** This review authorizes no runtime change and does not advance 4E2b, 4E2c or 4F.

## 1. Same workload, real request — PASS

The [profile runner](tests/s4_e2_profile.py#L145) reuses the unchanged scale checkpoint builder, controls and `sample` assertions. The validated, reopened fleet has 20 teams, 300 deployments, 100 ecosystem/package pairs, 3,000 releases and 600 advisories, with 30 installed packages per deployment. Both timing runs reported 16 native moments and 16 snapshots: one each on days `0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, 172`, and two on day `179`. The late scan corrected the day-172 deployment read from scan day 168 (`p04@2.0.0`) to 172 (`p04@1.0.0`); the `as_of=14&known=14` exposures status/body stayed exact. The controls passed with 318 open pairs, 1 accepted, 317 uncovered, and closable risk on all 180 eligible deployments. Removing coverage admits the accepted-only `p01` upgrade, and removing the `p03` requirement admits the otherwise blocked `p02` upgrade.

One uninstrumented control and five serial profiled first-use authenticated loopback requests each reopened a separate copy of the pre-plan checkpoint through the normal loader. All five matched the control's raw `201` body (14,803 bytes), with exactly the ordered `node-000` through `node-179` upgrades to `wren/p00@2.0.0`, rule-3 legality, and one shared slot out of two. Each file grew from 18,872,298 to 20,012,883 bytes. Reopen confirmed the plan, replay metadata and one appended day-179 moment and snapshot (16 to 17 each), preserving earlier history, moments and scans. Reopened retry matched status and raw bytes without changing the state or file size under the existing checks.

## 2. Separate spans inside the request — PASS

The interceptor enables the existing client `perf_counter()` interval from just before `connection.request` through the full body read, only for the fresh exchange. Fixture setup, controls, normal loading and reopen/replay are outside it. The profile does not run the standalone selector timer. The [probes](tests/s4_e2_profile.py#L106) delegate to the original full `deepcopy(original)` including history, the HTTP handler's selector, the appended `state_snapshot`, and `Store.replace`. The module-local copy proxy does not time the stdlib recursion separately or count the request-body copy. No lock, state publication, file operation or response sender is replaced with a no-op.

Each trace checked exactly one of each operation in this order: candidate copy → selector → appended snapshot → enter `Store.replace` → state JSON dump → write → flush → file `fsync` → atomic `os.replace` → directory `fsync` → return from `Store.replace` → `send_response(201)`. The real sync calls are distinguished by descriptor type, not descriptor number; the stream write return count equals the post-request file size. The [trace assertions](tests/s4_e2_profile.py#L39) require non-overlapping sibling spans and nonnegative remainders. The inclusive store span is state JSON + combined write/flush + the two syncs + atomic replacement + store remainder (including UTF-8 conversion). HTTP is copy + selector + snapshot + inclusive store + HTTP remainder. The write and flush detail rows below are not added a second time. These are wall times; proxy calls, clocks and descriptor checks add overhead, and the difference between separate runs is not an overhead estimate.

## 3. Reproduce and report — PASS for diagnostics; HTTP gate still fails

Ran these commands separately and serially from `stage-4/`, with `PYTHONDONTWRITEBYTECODE=1`:

| Command | Checker result |
| --- | --- |
| `python3 -m tests.s4_e2_scale --samples 5` | Exit **1**: `HTTP gate unmet: every fresh durable request must be < 1.000 s` |
| `python3 -m tests.s4_e2_profile --samples 5` | Exit **0**: all five traces, control equality and persistence assertions passed |
| `python3 -m unittest tests.test_s4_e2_scale -q` | Exit **0**: `Ran 1 test in 37.386s`, `OK` |

Both timing processes printed Python 3.12.3, Linux 7.0.0-57-generic x86-64, glibc 2.39 and AMD EPYC 9D64 (same as Builder; original Checker gate used EPYC 9D25). Four logical CPUs were visible; affinity was set to `[0, 1]` and `RLIMIT_AS` to 3,221,225,472 bytes. `MemTotal` was 8,189,820 kB; no cgroup `cpu.max` or `memory.max` value was reported. `/tmp` was tmpfs, with 4,096-byte blocks and 536,870,912 bytes available at start. The process caps match the dispatch, but the tmpfs `fsync` times do not establish crash durability or predict latency on the judge's disk. The focused unittest was separate, without added process caps. Full discovery was not run for this diagnostic slice.

Uninstrumented gate, seconds (all `201`, all bodies 14,803 bytes):

| Key | Durable HTTP | Standalone selector |
| --- | ---: | ---: |
| `fresh-1` | 2.819387 | 0.867277 |
| `fresh-2` | 2.573919 | 0.837403 |
| `fresh-3` | 2.716267 | 1.487237 |
| `fresh-4` | 2.721872 | 0.834426 |
| `fresh-5` | 2.571928 | 0.895552 |
| Min / median / max | 2.571928 / 2.716267 / 2.819387 | 0.834426 / 0.867277 / 1.487237 |

Profile, seconds (all `201`, sizes as in check 1):

| Phase | `fresh-1` | `fresh-2` | `fresh-3` | `fresh-4` | `fresh-5` | Min / median / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Durable HTTP | 2.671712 | 2.715417 | 2.871726 | 2.763469 | 2.635583 | 2.635583 / 2.715417 / 2.871726 |
| Full candidate copy | 1.628216 | 1.675196 | 1.705471 | 1.733041 | 1.595867 | 1.595867 / 1.675196 / 1.733041 |
| Selector (in request) | 0.663100 | 0.679173 | 0.812410 | 0.682536 | 0.679103 | 0.663100 / 0.679173 / 0.812410 |
| Appended snapshot | 0.063860 | 0.066829 | 0.066505 | 0.065032 | 0.065063 | 0.063860 / 0.065063 / 0.066829 |
| `Store.replace` (inclusive) | 0.314405 | 0.291913 | 0.284012 | 0.280872 | 0.293250 | 0.280872 / 0.291913 / 0.314405 |
| State JSON dump | 0.290196 | 0.268137 | 0.258930 | 0.257188 | 0.266437 | 0.257188 / 0.266437 / 0.290196 |
| Write + flush | 0.014321 | 0.014094 | 0.014026 | 0.014140 | 0.015237 | 0.014026 / 0.014140 / 0.015237 |
| Write (detail) | 0.014306 | 0.014076 | 0.014012 | 0.014130 | 0.015223 | 0.014012 / 0.014130 / 0.015223 |
| Flush (detail) | 0.000004 | 0.000005 | 0.000004 | 0.000004 | 0.000005 | 0.000004 / 0.000004 / 0.000005 |
| File `fsync` | 0.000005 | 0.000006 | 0.000005 | 0.000005 | 0.000005 | 0.000005 / 0.000005 / 0.000006 |
| Atomic replacement | 0.004927 | 0.004954 | 0.004985 | 0.004929 | 0.005923 | 0.004927 / 0.004954 / 0.005923 |
| Directory `fsync` | 0.000003 | 0.000004 | 0.000003 | 0.000003 | 0.000004 | 0.000003 / 0.000003 / 0.000004 |
| Store remainder | 0.004952 | 0.004718 | 0.006064 | 0.004606 | 0.005644 | 0.004606 / 0.004952 / 0.006064 |
| HTTP remainder | 0.002130 | 0.002306 | 0.003327 | 0.001989 | 0.002300 | 0.001989 / 0.002300 / 0.003327 |

## 4. Bounded next change and scope — PASS

The [Builder handoff](HANDOFF-S4E2A-PROFILE-BUILDER.md) identifies the full copy as the first target; Checker reproduced that ranking in every sample (median 1.675 s, vs. 0.679 s in the selector and 0.266 s in JSON). Holding the other spans fixed, even setting copy time to zero leaves **all five** Checker profiles above 1.000 s (1.030–1.166 s), compared with four of five Builder profiles. Checker's slowest `fresh-3` was 2.871726 s, so it needs to save more than 1.871726 s. Its full copy took 1.705471 s; even eliminating it leaves 1.166255 s, requiring over 0.166255 s in other savings. This is a per-request budget check using reported times, not a prediction.

Planner can scope the proposed plan-only candidate copy in [`mutations.py`](exposure_service/mutations.py#L94) as the first step, with detached mutable state and a new history list sharing published images only if they stay read-only. In particular, late scan projection [edits candidate history images](exposure_service/mutations.py#L81); do not generalize plan-only sharing to that writer. Require evidence for historical/current/`known` read and transfer isolation, exact retries, rollback before replacement and the existing publication/replay behavior after replacement. Reprofile to decide what else needs work. No fixture, search/scoring, format-2, lock or persistence shortcut is justified. Only the unchanged **uninstrumented** gate with all five requests strictly under 1.000 s, focused behavior and atomicity/transfer regressions, and full discovery can support a remediation approval.

`git diff --check`, `git diff --cached --check` and `git diff --check 14f18f1..157aa6a` passed. The Builder range adds only `tests/s4_e2_profile.py` and `HANDOFF-S4E2A-PROFILE-BUILDER.md`; the probe blob matches the handoff. The checked runtime, tests and handoff matched `157aa6a` in the shared checkout; commits after it in the checked checkout were documentation-only (the 4D1 recheck and a Planner status update). Stage 4 and the index were clean before this review. Existing outside-Stage-4 work was left untouched.

## Independent recheck from exact candidate `157aa6a`

I extracted `stage-4/` from commit `157aa6a54a223d64354963da1ea67e6a8e44a708` with `git archive` and ran from that copy, not the later shared HEAD. The candidate commit adds only the allowlisted runner and handoff, the probe blob matches the handoff, and the original scale fixture, runtime and specs are unchanged. `git diff --check`, `git diff --cached --check` and `git diff --check 14f18f1..157aa6a` passed. The checkout's Stage 4 and index were clean before the note was edited; no other work was touched.

1. **Same workload, real request — PASS.** The exact fixture reproduced the 300-deployment fleet, 16 moments and snapshots on the reviewed days, late-scan correction, byte-pinned `known` read, and accepted-risk and rule-3 controls. All five profiled first-use requests matched the uninstrumented control's raw `201` body (14,803 bytes), with 180 ordered upgrades sharing one slot. Every file grew from 18,872,298 to 20,012,883 bytes; the loader confirmed one new plan, moment and snapshot, unchanged prior history and scans, and identical replay status/body after disk reopen with unchanged state and file size on retry.
2. **In-request spans — PASS.** On inspection the probes call through to the real operations and the same monotonic send-to-full-body timer. All five traces checked the ten operation call counts, with exactly one `send_response(201)` after the real write, flush, file sync, atomic rename, directory sync, and return from `Store.replace`. The trace assertions passed and the printed store and HTTP sums reconcile to within rounding. UTF-8 conversion is in the store remainder; separate write and flush detail is already included in write + flush.
3. **Reproduce and report — PASS for diagnostics, gate still unmet.** With `PYTHONDONTWRITEBYTECODE=1` and a disposable in-repo `TMPDIR`, I ran these serially from the extracted `stage-4/`:

   | Command | Result |
   | --- | --- |
   | `python3 -m tests.s4_e2_scale --samples 5` | Exit **1**: `HTTP gate unmet: every fresh durable request must be < 1.000 s` |
   | `python3 -m tests.s4_e2_profile --samples 5` | Exit **0**: five complete traces and all control/reopen/replay assertions passed |
   | `python3 -m unittest tests.test_s4_e2_scale -q` | Exit **0**: 1 test in 38.642s, `OK` |

   Both timing runs used Python 3.12.3, Linux 7.0.0-57-generic x86-64, glibc 2.39, and AMD EPYC 9D64. Four logical CPUs were visible; both applied affinity `[0, 1]` and `RLIMIT_AS=3221225472` bytes. `MemTotal` was 8,189,820 kB; no cgroup `cpu.max` or `memory.max` was reported. This recheck used workspace storage rather than `/tmp` tmpfs: the runner's mount lookup printed `overlay`, and `stat -f` on the workspace scratch path reported `btrfs`. Block size was 4,096 bytes and about 151.26 GB was free. The run exercises the actual persistence path there, not judge hardware or a crash-durability test. These are elapsed times with instrumentation overhead included; differences across runs are not overhead estimates. No discovery run was made for this diagnostic. The extracted files and logs were removed.

   Seconds; each request returned `201` and 14,803 bytes. The standalone selector is recorded as gate output, not used to attribute HTTP time.

   | Gate measurement | `fresh-1` | `fresh-2` | `fresh-3` | `fresh-4` | `fresh-5` | Min / median / max |
   | --- | ---: | ---: | ---: | ---: | ---: | ---: |
   | Durable HTTP | 2.970068 | 3.056151 | 2.883506 | 2.769230 | 2.727579 | 2.727579 / 2.883506 / 3.056151 |
   | Standalone selector | 2.194353 | 0.814179 | 0.861961 | 0.839843 | 0.844900 | 0.814179 / 0.844900 / 2.194353 |

   | Profile measurement | `fresh-1` | `fresh-2` | `fresh-3` | `fresh-4` | `fresh-5` | Min / median / max |
   | --- | ---: | ---: | ---: | ---: | ---: | ---: |
   | Durable HTTP | 2.718821 | 2.908749 | 2.720036 | 2.645922 | 2.685963 | 2.645922 / 2.718821 / 2.908749 |
   | Full candidate copy | 1.607591 | 1.776169 | 1.574033 | 1.566331 | 1.585085 | 1.566331 / 1.585085 / 1.776169 |
   | Selector (in request) | 0.626697 | 0.648894 | 0.689997 | 0.638258 | 0.650591 | 0.626697 / 0.648894 / 0.689997 |
   | Appended snapshot | 0.066350 | 0.063848 | 0.064492 | 0.064490 | 0.064276 | 0.063848 / 0.064490 / 0.066350 |
   | `Store.replace` (inclusive) | 0.416058 | 0.417477 | 0.389252 | 0.374629 | 0.384077 | 0.374629 / 0.389252 / 0.417477 |
   | State JSON dump | 0.253012 | 0.263606 | 0.264445 | 0.255816 | 0.271389 | 0.253012 / 0.263606 / 0.271389 |
   | Write + flush | 0.046971 | 0.039750 | 0.040336 | 0.040637 | 0.039414 | 0.039414 / 0.040336 / 0.046971 |
   | Write (detail) | 0.046952 | 0.039737 | 0.040325 | 0.040624 | 0.039397 | 0.039397 / 0.040325 / 0.046952 |
   | Flush (detail) | 0.000005 | 0.000003 | 0.000004 | 0.000004 | 0.000005 | 0.000003 / 0.000004 / 0.000005 |
   | File `fsync` | 0.088794 | 0.092310 | 0.061757 | 0.055039 | 0.049625 | 0.049625 / 0.061757 / 0.092310 |
   | Atomic replacement | 0.008786 | 0.008328 | 0.008338 | 0.008275 | 0.008694 | 0.008275 / 0.008338 / 0.008786 |
   | Directory `fsync` | 0.012107 | 0.008762 | 0.009550 | 0.009493 | 0.009108 | 0.008762 / 0.009493 / 0.012107 |
   | Store remainder | 0.006387 | 0.004722 | 0.004827 | 0.005369 | 0.005847 | 0.004722 / 0.005369 / 0.006387 |
   | HTTP remainder | 0.002126 | 0.002362 | 0.002263 | 0.002214 | 0.001934 | 0.001934 / 0.002214 / 0.002362 |

4. **Bounded next change — PASS.** The full copy was the largest phase in every sample (median 1.585085 s); the selector and inclusive store had medians of 0.648894 s and 0.389252 s. Holding other phases fixed and subtracting the entire copy still leaves all five samples above the gate (1.079591–1.146003 s). The slowest total was `fresh-2` at 2.908749 s: it needs savings of more than 1.908749 s, including more than 0.132580 s beyond removing that entire copy. This is a timing budget, not expected savings. A plan-only candidate copy in `mutations.py` is the first change to evaluate, not a sufficient fix. Before sharing published history entries, establish that the plan path cannot mutate them; late-scan projection does mutate candidate history and must not inherit that change. Preserve snapshot isolation, read/transfer behavior, exact replay and the full atomic write and sync path, then reprofile before choosing the next optimization.

**4E2a-P remains approved for diagnostics only. 4E2a remains blocked on SPEC-4 criterion 20; 4E2b, 4E2c and 4F remain on hold.**
