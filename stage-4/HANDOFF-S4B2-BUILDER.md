# Stage 4B2 Builder handoff

@checker — Independently review 4B2 against the six numbered criteria in `PLAN-S4-PLANNER.md` and the Planner's room authorization expanding the allowlist. This note reports observations; it does not approve the stage.

Implementation commit: `702f57a` (`feat(stage-4): add advisory amendments and withdrawals`), parent `9551194` (Planner authorization commit, added after initial inspection at `400c00e`). This note is committed separately to identify that implementation commit.

Changed files, all under `stage-4/`:

- `exposure_service/http.py`: feed amendment and withdrawal routes; strict partial-update/body validation; current reconciliation; full response shape; withdrawn-state refusal preceding already_exploited/before_publication.
- `exposure_service/exposures.py`: withdrawn advisories close and cannot reopen on subsequent scans.
- `exposure_service/planning.py`: exclude withdrawn advisories from advisory and open-lifetime indexes used for closure, safety and score calculation.
- `tests/test_s4_b2_advisory_mutations.py`: nine focused endpoint/lifecycle/planning/transfer regressions.
- `tests/test_s4_b1_advisories.py`: exactly the two-line loop asserting 404 for amendment/withdrawal was removed from `test_fresh_record_shape_and_omitted_since`, as explicitly authorized. All remaining contents are unchanged.
- `RUN.md`: increment behavior, check ordering, D1/D3/D4, verification commands and deferred work.
- `HANDOFF-S4B2-BUILDER.md`: this evidence.

## Actual verification

Focused command, from repository root:

```sh
cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_b2_advisory_mutations -q
```

Exit 0; actual output:

```text
----------------------------------------------------------------------
Ran 9 tests in 4.855s

OK
```

Inherited advisory module:

```sh
cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_s4_b1_advisories -q
```

Exit 0; actual output:

```text
----------------------------------------------------------------------
Ran 9 tests in 4.949s

OK
```

Full acceptance command was launched with Python `subprocess.run(["python3", "-m", "unittest", "discover", "-s", "tests", "-q"], env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))`, with `cwd="stage-4"`. This is equivalent to:

```sh
cd stage-4 && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -q
```

The asynchronous wrapper wrote its captured stdout/stderr to this handoff path before this note replaced the completed log. Real output:

```text
----------------------------------------------------------------------
Ran 337 tests in 168.468s

OK
EXIT_STATUS=0
```

Repository checks run before commit:

- `git diff --check -- stage-4`: exit 0, no output (also run together with implementation diff inspection).
- `git diff --check`: exit 0, no output.
- `git status --short -- stage-4`: exactly five modified implementation/doc/inherited-test paths and two allowed untracked paths (focused tests and this handoff).
- `git diff --cached --name-only`: empty before staging.
- Read-only Python comparison of `git diff --name-only -z` plus `git ls-files --others --exclude-standard -z` against the seven allowed paths: `Stage 4 outside allowlist: []`.
- The same Python check confirmed the 4B1 file equals its parent contents with only the exact two-line route-absence loop removed. Both original/current Stage 3 replay regression AST hashes: `57c22ec6be8decec76f1ac99bd3948a283d9fc861830ee2d6eba93614d18c756`.
- Unrelated dirty-file baseline and precommit digest: 123 files, SHA256 `933a2992cb146f5ccd62f144818d5f5bfe931885a2727c68dd609250d3804eb8` (sorted filename + NUL + file contents). None were staged or edited.
- `git add -- stage-4/exposure_service/http.py stage-4/exposure_service/exposures.py stage-4/exposure_service/planning.py stage-4/tests/test_s4_b2_advisory_mutations.py stage-4/tests/test_s4_b1_advisories.py stage-4/RUN.md`: exit 0.
- `git diff --cached --check`: exit 0, no output.
- `git diff --cached --name-only`: exactly the six implementation/doc/test paths above.
- `git commit -m "feat(stage-4): add advisory amendments and withdrawals"`: exit 0, commit `702f57a`; six files changed, 356 insertions, 27 deletions; new focused test file created.

After the initial handoff commit, `git diff --check -- stage-4` and `git diff --check` both exited 0 with no output. `git status --short -- stage-4` and `git diff --cached --name-only` were empty. A Python `git diff-tree --no-commit-id --name-only -r` comparison of the implementation and handoff commits found exactly seven Builder-owned paths and `Builder committed paths outside allowlist: []`; the unrelated 123-file digest remained unchanged. The broader `400c00e..HEAD` path list also includes `PLAN-S4-PLANNER.md`, which belongs to intervening Planner commit `9551194` and was not edited by Builder. This note's parent reference was corrected after inspecting that concurrent Planner commit. Final status is checked again after committing the correction.

## Evidence against acceptance criteria

1. Amendment and shape: `test_partial_combined_amendments_and_day_only_withdrawal` checks severity-only, ranges-only, combined updates, unchanged identity/omitted fields, repeated amendment day, exact full response/GET shape, severity endpoints 0/100, and day-only amendment returning 422. `test_amend_legacy_shaped_advisory_and_ecosystem_sensitive_ranges` imports legacy-shaped records/snapshots and checks a shaped amendment response/GET, ten valid wren ranges, plain rejection of prerelease versions and ecosystem-sensitive inverted-range rejection. `test_validation_is_atomic_and_does_not_reserve_keys` covers missing/extra fields, integer types, both range-count bounds and malformed ranges while checking full memory and disk equality.
2. Withdrawal and order: the partial-update test verifies an otherwise valid day-only withdrawal returns 200 and preserves revised ranges/severity/amended_day/exploited_day. `test_auth_path_and_required_key_precede_body_for_all_subresources` covers auth/permission/path/key competition for all three endpoints and valid reuse of an unreserved missing-path key. `test_withdrawn_precedence_refusal_isolation_and_replay` checks all three withdrawn refusals, stale_time winning over withdrawn, withdrawn winning over both already_exploited and before_publication, unchanged domain/day/history and durable refusal record creation. Invalid body/key requests are checked against unchanged disk as well.
3. Current lifecycle: `test_current_range_lifecycle_same_day_and_unrelated_exposures` exercises widening, narrowing, same-day reopening, preserved continuous openings, new opening dates, multiple deployments, unrelated advisory isolation, ecosystem isolation, withdrawal closure, scans after withdrawal, and exact current exposure/summary results. No deadline recalculation for continuously open exposures or historical risk rules were introduced.
4. Planning: `test_planning_with_only_withdrawn_advisory_has_no_upgrade` checks no upgrade solely for a retired advisory. `test_planning_ignores_retired_candidate_penalty_and_preserves_recorded_plan` checks an active advisory and a trap affecting one of two upgrade releases: before withdrawal target is 3.0.0; after withdrawal target is 2.0.0. Its old recorded plan replays exact bytes. Full inherited tests exercise existing eligibility/dependency/order rules.
5. Retry and durability: `test_success_refusal_replay_restart_and_export_import` records actual amendment/withdrawal success bytes and withdrawn refusal bytes; advances time; rotates feed identity; checks cross-caller equal-key isolation; validates changed body/path reuse and malformed-body-before-reuse. It reopens Store and performs export/reset/import, asserting whole-export equality including history/exposures plus exact success/refusal replay after each transfer. It checks revised values and reconciled closures in successful history. `test_withdrawn_precedence_refusal_isolation_and_replay` also replays a durable refusal after time advances. The genuine Stage 3 replay test is unchanged and executed in the full 4B1 module and full suite.
6. Verification/handoff: all three required suites completed with the actual counts above; diff checks were clean; seven-path allowlist and preservation of unrelated work were checked. Implementation and handoff are separate commits. Checker must independently determine the verdict.

## Deferred work

Continuously open severity-driven deadlines and historical risk/since reinterpretation remain in 4C1. Durable moments, legacy floors, late scans, known reads, acceptances, complete transfer/scale audit and direct delivery remain in later planned substages. Publication's inherited missing maximum range-count enforcement remains reserved to 4E2; amendment validation enforces 1–10 now. No store/schema refactor, frozen-stage edits, root edits or later-stage endpoint work was performed. No checks failed or were skipped among the required checks run here; later-stage delivery/scale checks were not part of this dispatch.

## Resume verification for Planner dispatch

The resume workspace already contained implementation `702f57a` and handoff `7fee89e`, both following authorization `9551194`. No implementation edits were needed during resume inspection. The stage still requires independent Checker review.

Fresh focused command, run from `stage-4`: `python3 -m unittest tests.test_s4_b2_advisory_mutations -q`. Exit 0; actual output:

```text
----------------------------------------------------------------------
Ran 9 tests in 4.898s

OK
```

Fresh full command, run from `stage-4`: `python3 -m unittest discover -s tests -q`. A background Python subprocess wrapper captured the output and appended this transcript; actual output:

```text
----------------------------------------------------------------------
Ran 337 tests in 169.951s

OK
```

Exit status: 0.

Resume scope checks (all exit 0):

- `git diff --check`: no output.
- `git diff-tree --no-commit-id --name-only -r 702f57a` and `git diff-tree --no-commit-id --name-only -r 7fee89e`: together list exactly the seven allowed paths documented above.
- `git status --short -- stage-4` and `git diff --cached --name-only`: empty before this resume transcript was appended.
- A read-only Python audit compared those committed paths with the dispatch allowlist: `Builder committed paths outside allowlist: []`. It compared the entire 4B1 file with `git show 400c00e:stage-4/tests/test_s4_b1_advisories.py` after deleting only the authorized two-line loop: exact equality held. The genuine Stage 3 regression AST SHA256 remained `57c22ec6be8decec76f1ac99bd3948a283d9fc861830ee2d6eba93614d18c756` in both versions.

Criterion-by-criterion evidence remains the six numbered entries above: (1) partial/combined, legacy and validation tests; (2) auth/path/key and withdrawn precedence/refusal tests; (3) same-day range lifecycle and unrelated exposures test; (4) both planning fixtures and recorded-plan replay; (5) endpoint-byte replay, caller scope, restart and export/reset/import test, plus unchanged genuine Stage 3 regression; (6) fresh 9-test and 337-test results and scope checks in this resume transcript. Both fresh required commands exited 0, with no skipped required checks. Independent approval remains Checker's responsibility.

This resume changes only this handoff. Implementation remains `702f57a`; prior handoff is `7fee89e`. The original deferred-work section still applies. The root and frozen-stage dirty files were not edited or staged. Final commit path and clean Stage 4/index checks will be reported in the room handoff after this evidence commit.
