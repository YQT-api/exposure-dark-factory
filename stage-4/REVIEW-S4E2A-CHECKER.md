# 4E2a Checker review — BLOCKED on the one-second HTTP gate

Reviewed Builder candidate `c419018` (parent/dispatch `95acb5c`, approved base `7642815`) against the four [4E2a checks](PLAN-S4-PLANNER.md#active-dispatch--4e2a-fleet-scale-planner-verification). The [Builder handoff](HANDOFF-S4E2A-BUILDER.md) is reproducible. Checks 1, 2 and 4 pass; check 3 blocks [SPEC-4 criterion 20](SPEC-4.md#starting-policy-planner).

## 1. Full fleet and meaningful history — PASS

The validated day-zero seed and the reopened pre-plan store have 20 teams, 300 deployments, 100 distinct ecosystem/package pairs, 3,000 releases, 600 advisories and 30 installed packages per deployment. The runner builds all pre-plan history with authenticated HTTP, not synthetic moment records. There are 16 native moments and 16 snapshots with one each at days `0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, 172` and two at `179`. This covers every 14-day block and both ends of the horizon.

The day-172 scan arrives after the head reaches 179. `GET /deployments/node-299?as_of=172` changes from scan 168 (`p04@2.0.0`) to scan 172 (`p04@1.0.0`); the exposures read at `as_of=14&known=14` retains its status and bytes. The normal Store loader reopens the fixture. The checker run reported 318 open deployment/advisory pairs, 1 accepted on day 179, and 317 uncovered; all 180 eligible deployments have closable uncovered risk.

## 2. Fresh, deterministic and legal plans — PASS

The runner copies the persisted pre-plan checkpoint to a separate file for each sample, opens each through the normal loader, and submits a first-use key. Each fresh `201` has the same 14,803-byte body with the exact ordered `node-000` through `node-179` upgrades to `wren/p00@2.0.0`. These close uncovered `ADV-00-0`, pass rule 3, and use one shared target slot out of two available. The no-coverage control additionally picks the accepted-only `node-000`/`p01` upgrade. The `p02` upgrade fails its `p03` dependency; removing that dependency in a separate untimed control makes the otherwise attractive upgrade appear.

Every sample reopens with the recorded plan, one new native moment and one new snapshot at day 179 (17 of each total), unchanged earlier history and scans, and an exact status/body retry. The first state file grew from 18,872,298 to 20,012,883 bytes. Ordinary, joint, accepted-risk and bounded-frontier suites were retained; no planner or storage runtime changed.

## 3. One-second durable HTTP gate — BLOCKED

Reproduce from `stage-4/` with `PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5`. Checker ran this once, serially, before either unittest run. The timer spans sending the authenticated loopback `POST /plans` through reading the full `201` body. The normal locked mutation path runs unmodified, including history update, serialization, atomic replacement and file/directory `fsync`; fixture creation, startup load, reopen/replay assertions and standalone selector timing are outside the HTTP interval.

| First-use key | HTTP status | Durable HTTP (s) | Standalone selector (s) |
| --- | ---: | ---: | ---: |
| `fresh-1` | 201 | 2.208874 | 0.751097 |
| `fresh-2` | 201 | 2.081237 | 0.786808 |
| `fresh-3` | 201 | 2.307324 | 0.747073 |
| `fresh-4` | 201 | 2.086616 | 0.731204 |
| `fresh-5` | 201 | 2.156348 | 0.717133 |
| Min / median / max | | 2.081237 / 2.156348 / 2.307324 | 0.717133 / 0.747073 / 0.786808 |

**All five HTTP samples exceeded 1.000 s; the runner exited 1 with `HTTP gate unmet: every fresh durable request must be < 1.000 s`.** Selector-only results are not a pass and do not attribute the gap to any individual mutation step.

Context: Python 3.12.3, Linux 7.0.0-57-generic x86-64, glibc 2.39, AMD EPYC 9D25, four visible logical CPUs restricted to affinity `[0, 1]`, `MemTotal: 8189820 kB`, `RLIMIT_AS=3221225472` bytes. No `cpu.max` or `memory.max` value was read. These are the requested two-CPU/3 GiB process caps, not the judge hardware or storage. The files were on `/tmp` (tmpfs, 4,096-byte blocks, 536,870,912 bytes available at start); this measures the full persistence code path on that filesystem, not crash durability on the judge's disk.

For the next dispatch, first time the full candidate copy and appended snapshot separately in [`commit_mutation`](exposure_service/mutations.py#L94), then JSON encoding, file write, file/directory `fsync` and replacement in [`Store.replace`](exposure_service/store.py#L515). Use those measurements to scope a change, not the difference between the two independent timers. Keep the fixture/history density, search and scoring, atomic durability, reads, and replay bytes intact. Rerun the same uninstrumented five-sample HTTP gate and regressions after remediation.

## 4. Regression and handoff — PASS

Checker independently ran both commands from `stage-4/` with Python 3.12.3 and `PYTHONDONTWRITEBYTECODE=1`:

| Command | Tests | Elapsed | Result |
| --- | ---: | ---: | --- |
| `python3 -m unittest tests.test_s4_e2_scale -q` | 1 | 30.170s | `OK`, exit 0 |
| `python3 -m unittest discover -s tests -q` | 400 | 224.037s | `OK`, exit 0 |

Discovery was launched once, polled to completion and its temporary log directory removed. `git diff --check`, `git diff --cached --check` and `git diff --check 7642815..c419018` exited 0. The Builder range adds only `tests/s4_e2_scale.py`, `tests/test_s4_e2_scale.py` and `HANDOFF-S4E2A-BUILDER.md`; the only other path since `7642815` is the Planner dispatch. Stage 4 and the index were clean before writing this review. Pre-existing artifacts outside Stage 4 were left untouched.

4E2a is not approved. Planner should scope a narrow performance follow-up for Builder; 4E2b, 4E2c and 4F remain on hold.
