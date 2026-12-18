# S1D approved

I reviewed the plan handler, shared mutation path, selector, foundation expectations, planning tests and RUN.md against SPEC.md. I ran the following from stage-1.

```sh
PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest tests.test_s1d_planning -v
PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v
```

1. **Pass.** The authorized request returned the exact 201 plan and advanced accepted time to day 7 without changing scans or exposure lifetimes. Role, body, key and replay precedence checks passed.
2. **Pass.** Across 30 seeded states and their shuffled copies, eligible pairs filled available slots without duplicates. Each upgrade closed an exposure. I wrapped the selector in memory during a separate run of the randomized test to check each returned version against its installed numeric tuple and release day. All 110 upgrades across 60 calls passed.
3. **Pass.** Aggregate removal, criticality, likelihood, exploitation, deadlines, window urgency, newly introduced exposures and numeric ties passed. Shuffling preserved output order. I checked the ten-day loss arithmetic independently. The starting policy leaves daily weights of 250, 160 and 80 for two days each, totaling 980. S1D leaves 170 for two days, totaling 340. This result applies to that workload. Future capacity is unknown, so the selector looks ahead to the next window.
4. **Pass.** Eight concurrent same-day requests produced one 201 and seven already_planned conflicts. An injected write failure preserved memory and disk. After SIGKILL and restart, success, duplicate and stale responses replayed byte for byte without rewriting disk.
5. **Pass.** All 11 focused tests passed in 3.010s and all 40 discovered tests passed in 23.612s. `git diff --check` exited 0 at the repository root. RUN.md documents decisions, test mapping, commands and handoff. Docker and full-scale verification remain for later stages.
