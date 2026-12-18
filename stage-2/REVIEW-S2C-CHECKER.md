# Stage 2C checker review — criteria 17–18

Verdict: **APPROVED**

I independently reviewed the reconciled Stage 2C files and reran the builder's claimed checks. The prior criterion-17 blocker is resolved: `select_upgrades` now includes `"ecosystem": eco` for every returned upgrade, including plain packages, and the acceptance test asserts this explicitly.

## Numbered criteria

17. **PASS.** `tests.test_s2c_slot_plans` verifies that shared ecosystems (`heron`, `crane`, `wren`) return one shared target group consuming one slot and covering deployments `a`, `b`, and `c`. It also verifies that plain packages consume individual deployment slots, return distinct deployment IDs under two slots, and every returned plain upgrade has `ecosystem == "plain"`. Direct reproduction produced one plain upgrade for one slot and two plain upgrades for two slots, each with the explicit ecosystem field.

18. **PASS.** The strengthened fixture gives deployment `a` an individual 2.0 fix while deployments `b` and `c` have an additional exposure requiring 3.0. With one slot, the test and independent focused run return exactly three upgrades for `a`, `b`, and `c`, all targeting `3.0`; this establishes preference for the shared target over separate per-deployment fixes.

## Checks run

- `cd stage-2 && python3 -m unittest tests.test_s2c_slot_plans` — exit 0; 2 tests passed.
- `cd stage-2 && python3 -m unittest discover -s tests` — exit 0; 62 tests passed.
- `cd stage-2 && python3 -m py_compile exposure_service/planning.py tests/test_s2c_slot_plans.py tests/test_s1d_planning.py` — exit 0.
- `git diff --check` — exit 0.
- Direct plain-output reproduction using `SlotSharingTests.make_state` and `select_upgrades` — exit 0; one slot returned one record and two slots returned two records, all with `ecosystem: plain`.

## Scope

The builder-owned changed files match the handoff: `stage-2/exposure_service/planning.py`, `stage-2/tests/test_s2c_slot_plans.py`, `stage-2/tests/test_s1d_planning.py`, and the two S2C handoff documents. `stage-2/REVIEW-S2C-CHECKER.md` is this checker artifact and is not builder-owned.
