# 4E2a-P Builder handoff — durable HTTP phase attribution

**Disposition:** Ready for independent profile review. SPEC-4 criterion 20
still blocks 4E2a: the unchanged durable HTTP gate exited **1**, and all five
requests exceeded 1.000 s. No remediation is included; 4E2b, 4E2c, and 4F stay
on hold.

The Builder base is Planner dispatch `14f18f1`, following Checker review
`51ad74d` of fixture/gate `c419018`. The candidate is the commit containing
this handoff and the new [`tests/s4_e2_profile.py`](tests/s4_e2_profile.py)
(probe blob `5c098f0b6c10f75034021743b6f72611700b96f8`). Those are the only two
added paths.

## 1. Workload and behavior

- The runner reuses the original checkpoint builder, fleet and control checks,
  and full `sample` verification. The checkpoint has 20 teams, 300 deployments,
  100 ecosystem/package pairs, 3,000 releases, 600 advisories, and 30 installed
  packages per deployment. It starts with 16 native moments and 16 snapshots:
  one each on days 0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, and
  172; two on day 179. The late scan corrects `as_of=172` from scan day 168
  (`p04@2.0.0`) to scan day 172 (`p04@1.0.0`), with byte-exact preservation of
  the pinned `as_of=14&known=14` exposures response.
- There were 318 open pairs, one accepted and 317 uncovered. All 180 eligible
  deployments had closable uncovered risk. The no-acceptance control adds
  `node-000`/`p01`; the rule-3 control makes the blocked `p02` upgrade appear
  only when its `p03` dependency is removed. Each plan has the exact ordered
  180 upgrades to `wren/p00@2.0.0` on `node-000` through `node-179`, passes
  combined requirements, and uses one shared target slot out of two.
- The untimed uninstrumented control and each of the five serial instrumented
  requests use a first-use key on a separate normally loaded copy of the same
  persisted checkpoint. All six returned identical raw `201` bodies (14,803
  bytes) and grew their state file from 18,872,298 to 20,012,883 bytes. All
  six passed the disk reopen and byte-exact HTTP replay assertions: the plan,
  request metadata, and one appended native moment and snapshot at day 179
  persisted (16 → 17 of each), scans and prior history/moments matched, and
  replay left the reopened state and file size unchanged. The probe also
  checked the write count in bytes against the post-request file size.

## 2. Measurement method

The unchanged HTTP client uses `perf_counter()` from just before sending the
loopback `POST /plans` through reading the entire body. The runner intercepts
only the fresh exchange inside the existing fixture helper to enable its
HTTP timer and install the probes; fixture setup, copies, normal loads,
controls, legality checks, reopen, and replay are outside the timer. The
profile does not run a separate selector measurement.

Server spans use the same monotonic wall clock and call through to the original
operations. A module-local `copy` proxy times the full candidate `deepcopy`
(including the original history), without instrumenting the stdlib recursion
or idempotency request-body copy. Wrappers at the mutation snapshot call and
HTTP handler's selector call time the real appended snapshot and selection.
The inclusive `Store.replace` wrapper encloses state `json.dumps`, the binary
file's write and explicit flush, regular file `fsync`, atomic `os.replace`,
and directory `fsync`. A descriptor `fstat` distinguishes the two syncs,
including when the directory reuses the file's descriptor number. The original
stream, locks, publication, file operations, and response sender all run.

For **each** sample, the runner checked exactly one call each to the candidate
copy, selector, snapshot, `Store.replace`, state JSON dump, write, flush, file
`fsync`, atomic replace, directory `fsync`, and `send_response(201)`. It checked
this order: copy → selector → snapshot → enter store replace → JSON → write →
flush → file sync → atomic replace → directory sync → return from store
replace → send `201`. It checked no overlap among siblings and nonnegative
remainders. The report reconciles each sample before rounding:

- `Store.replace` = state JSON + combined write/flush + file sync + atomic
  replace + directory sync + store remainder. The combined write/flush span
  is from the start of write to the end of flush; the individual write and
  flush spans are detail within it. UTF-8 conversion (`str.encode`) is in
  the store remainder, along with opening/closing files and directory,
  publication, cleanup, and wrapper gaps (including the extra `fstat`s).
- HTTP = candidate copy + selector + appended snapshot + inclusive
  `Store.replace` + HTTP remainder. The remainder includes request parsing,
  auth, intervening mutation/replay bookkeeping, response encoding and send,
  loopback transfer, scheduling, and wrapper overhead outside the spans.

The extra clock reads, proxy calls and descriptor checks are overhead; no
correction was applied. This is wall time, so samples include scheduling and
can vary between runs. A cross-run difference cannot estimate probe overhead
or attribute any phase. On tmpfs the sync spans are at microsecond scale;
these runs exercise the real durability path on this filesystem and do not
predict sync latency or establish crash durability on the judge's disk.

## 3. Commands, exit codes, and samples

Ran separately and serially from `stage-4/`:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m tests.s4_e2_scale --samples 5
python3 -m tests.s4_e2_profile --samples 5
python3 -m unittest tests.test_s4_e2_scale -q
```

- Original uninstrumented gate: **exit 1**,
  `HTTP gate unmet: every fresh durable request must be < 1.000 s`.
- Profile: **exit 0**, five complete traces with identical responses and
  persistence checks. There is no sub-second gate on instrumented durations.
- Focused fixture: **exit 0**, `Ran 1 test in 39.290s`, `OK`. Full
  discovery was not run in this diagnostic slice.

Both timing commands reported Python 3.12.3, Linux 7.0.0-57-generic x86-64,
glibc 2.39, and AMD EPYC 9D64 88-Core Processor (Checker: EPYC 9D25). Both
saw four logical CPUs (`[0, 1, 2, 3]`) and applied affinity `[0, 1]` and
`RLIMIT_AS=3221225472` bytes. `MemTotal` was 8,189,820 kB; no cgroup `cpu.max`
or `memory.max` value was read. Both used `/tmp` on tmpfs with 4,096-byte
blocks and 536,870,912 available bytes at the start. The process caps and
filesystem type match Checker's report; the CPU model differs. The focused
fixture ran in a separate process with no added affinity or address-space cap.

Uninstrumented gate, seconds (all status `201`; all body sizes 14,803 bytes):

| Key | Durable HTTP | Standalone selector |
| --- | ---: | ---: |
| `fresh-1` | 2.973049 | 0.839579 |
| `fresh-2` | 2.683629 | 0.894065 |
| `fresh-3` | 2.903532 | 1.046885 |
| `fresh-4` | 4.183588 | 1.122956 |
| `fresh-5` | 2.921284 | 0.942796 |
| Min / median / max | 2.683629 / 2.921284 / 4.183588 | 0.839579 / 0.942796 / 1.122956 |

The gate reported state size 18,872,298 → 20,012,883 bytes for its first
sample. The standalone selector readings are retained as gate output only.

Profile, seconds (all status `201`; sizes as in §1):

| Phase | `fresh-1` | `fresh-2` | `fresh-3` | `fresh-4` | `fresh-5` | Min / median / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Durable HTTP | 2.935377 | 3.211979 | 2.616193 | 2.714320 | 2.568682 | 2.568682 / 2.714320 / 3.211979 |
| Full candidate copy | 1.618845 | 1.914925 | 1.597340 | 1.570334 | 1.570412 | 1.570334 / 1.597340 / 1.914925 |
| Selector (in request) | 0.961082 | 0.722553 | 0.667331 | 0.782733 | 0.652785 | 0.652785 / 0.722553 / 0.961082 |
| Appended snapshot | 0.063512 | 0.097746 | 0.066738 | 0.069142 | 0.064965 | 0.063512 / 0.066738 / 0.097746 |
| `Store.replace` (inclusive) | 0.289290 | 0.471212 | 0.282684 | 0.290107 | 0.278327 | 0.278327 / 0.289290 / 0.471212 |
| State JSON dump | 0.265103 | 0.444335 | 0.258558 | 0.266536 | 0.253294 | 0.253294 / 0.265103 / 0.444335 |
| File write + flush | 0.014151 | 0.015415 | 0.013946 | 0.013687 | 0.014824 | 0.013687 / 0.014151 / 0.015415 |
| Write (within write + flush) | 0.014132 | 0.015403 | 0.013933 | 0.013677 | 0.014811 | 0.013677 / 0.014132 / 0.015403 |
| Flush (within write + flush) | 0.000005 | 0.000003 | 0.000004 | 0.000003 | 0.000004 | 0.000003 / 0.000004 / 0.000005 |
| File `fsync` | 0.000005 | 0.000005 | 0.000005 | 0.000005 | 0.000005 | 0.000005 / 0.000005 / 0.000005 |
| Atomic replacement | 0.005180 | 0.006166 | 0.005589 | 0.005334 | 0.005395 | 0.005180 / 0.005395 / 0.006166 |
| Directory `fsync` | 0.000003 | 0.000004 | 0.000003 | 0.000003 | 0.000004 | 0.000003 / 0.000003 / 0.000004 |
| Store remainder | 0.004848 | 0.005287 | 0.004583 | 0.004541 | 0.004806 | 0.004541 / 0.004806 / 0.005287 |
| HTTP remainder | 0.002648 | 0.005544 | 0.002099 | 0.002003 | 0.002192 | 0.002003 / 0.002192 / 0.005544 |

## 4. Recommended first change (reserved for 4E2a-R)

The full candidate copy is the largest phase in every profile, taking
1.570–1.915 s (median 1.597 s). Start with one change in
[`exposure_service/mutations.py`](exposure_service/mutations.py): for a fresh
`POST /plans`, make a private candidate with a detached mutable head, replay
records and moments, plus a new history list that shares the already-published
read-only snapshot entries and baseline image. Keep the new snapshot detached
and the full format-2 serialization and locked replace path intact. Sharing
would be safe only if those published images remain immutable; audit the
aliasing on current, `as_of` and `known` reads and across later mutations,
scan projection and transfer. Keep rollback before replacement, publication
and failure/replay after replacement, and exact response bytes unchanged.

**No narrow fix is shown sufficient by these measurements.** The slowest
profile (`fresh-2`, 3.211979 s) needs to shed **more than 2.211979 s**. Even
subtracting its entire 1.914925 s copy leaves 1.297054 s; at least another
0.297054 s must be removed, strictly more to beat the gate. Removing the copy
entirely would still leave four of five profiled samples over the limit.
`fresh-1` also has only 0.038918 s for everything beyond its in-request
selector, and the snapshot alone took 0.063512 s. These are per-request
budget calculations; they are not predictions of what a change will save.
Reprofile after the copy change to decide what further work to scope. Preserve
history, scoring and search frontier, fixture density, and both `fsync`s;
after remediation the unchanged uninstrumented gate still needs all five
requests under 1.000 s, plus the focused, atomicity/transfer, and full
regression checks.

## Repository verification

`git diff --check`, `git diff --cached --check`, and the Builder range diff
check passed. The range contains only the two allowlisted additions. Stage 4
and the index are clean after commit; pre-existing work outside Stage 4 was
left untouched. No state files or logs are committed.
