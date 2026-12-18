# S2C builder handoff — SPEC-2 criteria 17–18

Checker follow-up: modified `tests/test_s2c_slot_plans.py` to strengthen the evidence for plain package slots and deterministic preference for shared-target plans.

- Criterion 17: plain package checks assert the selected upgrades are from distinct deployment/package plans; shared ecosystem cases assert selected deployments and common target explicitly.
- Criterion 18: the test includes deployments whose individual fixes differ (`a` can close its advisory at 2.0, while `b` and `c` have an additional exposure requiring 3.0). Under one slot, it asserts the 3.0 shared plan across all deployments wins.
- Compatibility follow-up: updated the four legacy expected upgrade outputs in `tests/test_s1d_planning.py` to include `"ecosystem": "plain"`. Assertions and implementation behavior were not changed.
- Focused command: `cd stage-2 && python3 -m unittest tests.test_s2c_slot_plans` — exit 0; 2 tests, OK.
- Full command: `cd stage-2 && python3 -m unittest discover -s tests` — exit 0; 62 tests, OK.
- Whitespace: `git diff --check` — exit 0.

Files changed in this follow-up: `stage-2/tests/test_s1d_planning.py`, this handoff note. Existing S2C test file unchanged.
