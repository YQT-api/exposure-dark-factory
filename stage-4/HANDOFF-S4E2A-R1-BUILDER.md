# Stage 4E2a-R1 Builder handoff

Base: `9c1acf4`. Candidate tested: `fa223d0`.

**Criterion 20: the candidate passed the strict timing gate in this Builder run on tmpfs; independent Checker verification is pending.** The slowest durable HTTP request was 0.978378 s, 0.021622 s below 1.000 s. Tmpfs sync latency is not evidence of disk-backed performance.

All commands below ran from `stage-4/`. The prior saved scale logs predate `fa223d0`; no recorded candidate timing output was found. The scale command was run exactly once for this handoff.

| Command | Exit | Output |
| --- | ---: | --- |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5` | 0 | Five fresh durable HTTP 201 responses; timings below |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q` | 0 | `Ran 5 tests in 36.964s`; `OK` |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s1d_planning tests.test_s4_c2b2_late_scans tests.test_s4_c3_known_reads tests.test_s4_d2_accepted_planning tests.test_s4_e1_transfer -q` | 0 | `Ran 36 tests in 19.870s`; `OK` |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q` (existing record; not rerun) | 0 | `Ran 405 tests in 277.898s`; `OK` |

The two focused unittest commands used `export TMPDIR="$PWD"`. The scale run used the default temporary directory and reported Python 3.12.3, affinity `[0, 1]`, a 3 GiB address-space limit, and tmpfs (4096-byte blocks).

| Sample | Durable HTTP (s) | Selector (s) |
| --- | ---: | ---: |
| fresh-1 | 0.907087 | 0.149144 |
| fresh-2 | 0.978378 | 0.121722 |
| fresh-3 | 0.742624 | 0.272505 |
| fresh-4 | 0.575141 | 0.387240 |
| fresh-5 | 0.683267 | 0.125941 |
| Min / median / max | 0.575141 / 0.742624 / 0.978378 | 0.121722 / 0.149144 / 0.387240 |

The runner reported 318 open exposures (1 accepted), 180 eligible deployments, and a deterministic 180-row plan with 1 of 2 slots used. Each response was 14,803 bytes. Native moments and snapshots each grew from 16 to 17; persisted state grew from 18,872,298 to 20,012,883 bytes. The gate compares each durable HTTP timing, not the separate selector timing, with strict `< 1.000 s`.

The scale runner cleaned its temporary fixture and sample stores; the focused suites left no new Stage 4 artifacts. The pre-existing `stage-4/.r1-discovery.ftdN8w/{output,exit}`, `.s4e2a-check-gate.{log,exit}`, and `.s4e2a-r1.SIPDbK/` were left untouched and uncommitted. This handoff records the new evidence and is the only file changed in the handoff commit. No implementation, tests, submission materials, or later Stage 4 work were changed.

NEXT: checker
