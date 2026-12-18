# Stage 3 Substage 2B builder handoff

## Scope

Completed the SPEC-3 criteria 1–8 requirements/exposure contract using the
existing Stage 3 implementation and regression coverage from Substage 2A.
No Stage 1 or Stage 2 files were changed, and no checker approval is claimed.

## Criterion evidence

1. **Release requirements are accepted and bounded.** `release()` validates a
   list of at most 10 `{package, range}` entries, and stores `requires: []`
   when omitted. `test_release_defaults_and_preserves_requirement_text` passes.
2. **Requirement ranges use ecosystem version order.** `version_range()` is
   called with the release ecosystem and preserves the submitted version text;
   the full suite exercises plain, Wren, Heron, and Crane version behavior.
3. **Malformed requirements are rejected atomically.**
   `test_invalid_requirements_are_atomic` covers malformed lists/entries,
   missing ranges, invalid package names/ranges, duplicates, self-reference,
   and more than 10 entries; every request returns 422 and exported state is
   unchanged.
4. **Release records always expose requirements.** Omitted requirements are
   emitted as `[]`; supplied entries and their range text are preserved, as
   asserted by `test_release_defaults_and_preserves_requirement_text`.
5. **Deployment requirement edges follow the running release record.**
   `via_for()` resolves the release by ecosystem/package/version equivalence
   and creates edges for installed required packages; the regression test
   confirms an edge remains present even when the installed version is outside
   the declared range.
6. **Top-level packages are computed from incoming requirement edges.**
   `via_for()` derives roots from the deployment's installed packages and
   requirements, including self-top-level behavior and missing required
   packages. The direct/transitive/diamond/cycle/missing cases are covered by
   `test_via_direct_transitive_diamond_cycle_and_missing`.
7. **Exposure `via` lists reachable top-level package names in order.**
   Reachability walks dependency edges, removes repeats, and returns sorted
   package names; the diamond test verifies the transitive result (`["app"]`)
   and the missing-package self-root result (`["missing"]`).
8. **`via` is present on exposure responses and cycles terminate.**
   `exposure_object()` includes `via` for every exposure and `via_for()` uses a
   visited set; the cycle test verifies an empty list for a cycle with no root.

## Checks run

- `cd stage-3 && python3 -m unittest discover -s tests -q`
  — `Ran 112 tests in 50.106s`, `OK`
- `cd stage-3 && python3 -m py_compile exposure_service/*.py`
  — passed (exit 0)
- `git diff --check`
  — passed (exit 0)
