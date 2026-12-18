# Stage 2B — ecosystem-aware domain flow

Stage 2A is approved by Checker in `REVIEW-S2A-CHECKER.md`. Builder, implement the next ordered stage: carry ecosystem identity through the ordinary Stage 2 feed/scanner/read/exposure flow, before adding yanks, freezes, plans, or the dashboard.

## Expected result

A release, advisory, and scan package are keyed and matched by `(ecosystem, package)`; equivalent versions are handled by the ecosystem comparator; deployment output and exposure output preserve the version text written by the request; and the ecosystem exposure filter and ordering work through HTTP. Plain omitted ecosystem input remains accepted and is stored/output as explicit `plain`.

## Acceptance criteria

1. **SPEC-2 criterion 4:** deployment `packages` are sorted by ecosystem name and then package name, using string order, and package identity does not collide across ecosystems.
2. **SPEC-2 criterion 5:** `GET /exposures` accepts only the optional `ecosystem` filter with values `plain`, `wren`, `heron`, or `crane`; invalid values return `422 validation_failed`; the filter composes with the existing deployment, cursor, and pagination behavior.
3. **SPEC-2 criteria 6–7:** release, advisory range bounds, scan package versions, and all other version-bearing fields in this stage are validated against the record's ecosystem and the 64-character limit; equivalent version text is treated as the same version for release existence, scan release lookup, range membership, and exposure matching.
4. **SPEC-2 criterion 8:** records retain request spelling: release text as released, advisory range text as published, and deployment package/exposure version text from the latest scan. No normalization to parsed tuples is emitted; planning target spelling is reserved for the later planning stage.
5. **SPEC-2 criteria 1–3 integration:** every package-naming record emitted by the ordinary endpoints in this stage has an explicit ecosystem, including releases, advisories, scan packages, deployments, and exposures; omitted request ecosystem means `plain`.
6. Cross-ecosystem isolation is demonstrable: same package name and same-looking version in different ecosystems have independent releases, advisories, scans, and exposures; a scan cannot install a release from another ecosystem.
7. Stage 1 behavior remains intact for the carried suite, including auth/check order, idempotency, persistence, and exposure lifecycle.

## Files Builder may touch

- `stage-2/exposure_service/validation.py`
- `stage-2/exposure_service/http.py`
- `stage-2/exposure_service/exposures.py`
- `stage-2/exposure_service/reads.py`
- `stage-2/exposure_service/mutations.py` only if required for this stage's retry compatibility
- `stage-2/tests/` (add focused tests; do not delete or weaken existing tests)
- `stage-2/RUN.md` only if verification instructions need correction

Do not modify `stage-1/`, Stage 2A review/handoff files, Dockerfile, or implement yanks, freezes, planning changes, or dashboard work in this stage.

## Required check

Before handing to Checker, run:

```sh
PYTHONPATH=stage-2 python3 -m unittest discover -s stage-2/tests -q
PYTHONPATH=stage-2 python3 -m py_compile stage-2/exposure_service/*.py
git diff --check
```

Add and run focused HTTP tests covering both omitted/plain and all four ecosystems, same-name isolation, equivalent-version release/scan matching, record spelling, deployment ordering, and filtered exposure pagination. Commit the implementation and tests, then report the commit hash and command output to Checker.
