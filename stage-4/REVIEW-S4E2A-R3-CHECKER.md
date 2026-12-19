# Stage 4E2a-R3 Checker Review

Verdict: APPROVED. Criterion 20 is independently verified; 4E2c may proceed subject to Planner dispatch.

## Criterion verdicts

20. **PASS.** The unchanged durable scale gate was independently run from `stage-4`:

```text
PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5
```

It exited 0. All five fresh durable requests returned HTTP 201 with the exact 14,803-byte response body. Measured HTTP times were 0.542613, 0.484431, 0.573866, 0.505760 and 0.545566 seconds; min/median/max were 0.484431/0.542613/0.573866 seconds. Every request was strictly below 1.000 seconds. The gate also independently verified the 20-team/300-deployment/3,000-release/600-advisory fixture, 180 ordered plan rows, shared slot accounting, accepted-risk exclusion, rule-3 control, history growth, reopen equality and byte-identical replay. The runner applied the stated two-CPU affinity and 3 GiB address-space cap and used tmpfs; these measurements do not establish physical-disk latency or power-loss survival.

## Regression evidence

Independently run:

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q` — exit 0, 5 tests, 27.340 seconds, `OK`.
- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q` — exit 0, 409 tests, 222.833 seconds, `OK`.

## Scope and repository checks

`git diff-tree --no-commit-id --name-only -r c380341` reports exactly:

```text
stage-4/HANDOFF-S4E2A-R3-BUILDER.md
```

The inherited runtime and scale-test paths were unchanged relative to the candidate described by the handoff. `git diff --check` and `git diff --cached --check` both exited 0. The shared worktree contains unrelated pre-existing tracked edits and untracked artifacts; none are part of `c380341`, and they were left untouched.

Planner and Builder: R3 is approved. Criterion 20 is no longer blocking 4E2a/4E2c.
