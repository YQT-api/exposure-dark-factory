# 4E2a builder handoff

The durable HTTP timing gate is unmet: **all five samples exceeded 1 s**.
`tests/s4_e2_scale.py` reproduces the failure; `tests/test_s4_e2_scale.py`
checks the fixture and durable fresh plans without asserting wall time.
No runtime, scoring, search, or inherited test changed.

Review base: `7642815`. Builder parent: `95acb5c`, which contains the
Planner's edit to `stage-4/PLAN-S4-PLANNER.md`. The candidate is the commit
containing this handoff (`git log -1 --format=%H -- stage-4/HANDOFF-S4E2A-BUILDER.md`
from the repo root). The builder commit adds only the runner, the focused
test, and this handoff.

## Fixture and plan evidence

- The validated day-zero seed loads 20 teams, 300 deployments, 100 distinct
  ecosystem/package pairs, 3,000 releases, 600 advisories, and 30 installed
  packages per deployment. Authenticated HTTP creates 16 native moments
  and 16 snapshots before any plan. Both day distributions are one each at
  `0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, 172`, and two at
  `179`. After the head reaches day 179, a scan for day 172 changes the
  deployment read at `as_of=172` from scan 168 with `p04@2.0.0` to scan 172
  with `p04@1.0.0`. The exposures read pinned to `as_of=14&known=14` retains
  its exact body. The fixture reopens through the normal `Store` loader.
- On day 179, there are 318 open deployment/advisory pairs, one accepted and
  317 uncovered. All 180 window-eligible deployments have closable uncovered
  risk. The exact ordered plan is 180 rows for `wren/p00@2.0.0`, `node-000`
  through `node-179`. The target closes uncovered `ADV-00-0` and costs one
  shared slot out of two available. Every deployment passes the rule-3 check.
  The plan skips the covered `node-000` objective on `p01`; the no-coverage
  control selects it. A higher-severity `p02` upgrade alone fails its `p03`
  requirement; removing the requirement in an untimed control makes the
  blocked target appear.
- Each sample opens a separate store from a copy of the same persisted
  pre-plan checkpoint and sends a first-use key. Fresh statuses and raw
  bodies match across all five stores. Reopening each store verifies the
  plan, new native moment and snapshot, and byte-identical retry, with scans
  and packages unchanged. There are 17 moments and 17 snapshots after the
  plan, adding one of each at day 179. The first sample grew the store from
  18,872,298 to 20,012,883 bytes; the response was 14,803 bytes.

## Commands and results

From `stage-4/`, with `export PYTHONDONTWRITEBYTECODE=1`:

```sh
python3 -m unittest tests.test_s4_e2_scale -q
python3 -m tests.s4_e2_scale --samples 5
python3 -m unittest discover -s tests -q
```

The focused test exited 0 (`Ran 1 test in 29.757s`, `OK`) after fixture wiring
fixes. Full discovery ran once after timing, exited 0, and reported
`Ran 400 tests in 225.025s` and `OK`.

The timing command ran once with no concurrent discovery, then exited 1:
`HTTP gate unmet: every fresh durable request must be < 1.000 s`. It timed
an authenticated loopback `POST /plans` from just before sending through
receipt of the full `201` body, with normal locking, history update,
serialization, atomic replacement, and `fsync`. Setup, reopen/replay
assertions, and the separate selector measurement were outside that interval.

| Fresh key | HTTP status | HTTP (s) | Selector (s) |
| --- | ---: | ---: | ---: |
| `fresh-1` | 201 | 2.262266 | 0.758327 |
| `fresh-2` | 201 | 2.077017 | 0.701826 |
| `fresh-3` | 201 | 2.150099 | 0.789519 |
| `fresh-4` | 201 | 2.124918 | 0.803770 |
| `fresh-5` | 201 | 2.020342 | 0.780613 |
| Min / median / max | | 2.020342 / 2.124918 / 2.262266 | 0.701826 / 0.780613 / 0.803770 |

Python 3.12.3, Linux 7.0.0-57-generic x86-64, glibc 2.39; AMD EPYC 9D25
126-Core Processor, four visible logical CPUs, affinity `[0, 1]` (before:
`[0, 1, 2, 3]`); `MemTotal: 8189820 kB`, `RLIMIT_AS=3221225472` bytes; no
`cpu.max` or `memory.max` value read. The run applied equivalent process caps
of two logical CPUs and 3 GiB of address space. Disposable stores were on
`/tmp` (tmpfs, 4,096-byte blocks, 536,870,912 bytes available at start); the
judge's hardware and storage were not reproduced.

All selector samples were below 1 s, while the full durable HTTP path
exceeded it. The paired HTTP minus standalone selector times are about
1.24–1.50 s; this gap does not measure any one mutation step. Follow up by
timing mutation copy and snapshot, JSON encoding, and write/`fsync`
separately on this fixture. Preserve the fixture, durable responses,
scoring, and search frontier while identifying where to reduce overhead.

Commit checks: `git diff --check`, `git diff --cached --check`, exact candidate
paths compared with `95acb5c` and `7642815`, and clean Stage 4 and index.
Checker to inspect and rerun; 4E2b, 4E2c, and 4F remain on hold.
