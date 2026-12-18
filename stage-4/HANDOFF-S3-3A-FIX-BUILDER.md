# S3-3A recovery — Builder handoff

Commit: `S3-3A recovery checkpoint` (commit subject).

Files in this checkpoint (exactly):
- `stage-3/exposure_service/planning.py`
- `stage-3/tests/test_s3_3a_planning.py`
- `stage-3/HANDOFF-S3-3A-FIX-BUILDER.md`
- `stage-3/REVIEW-S3-3A-FIX-CHECKER.md`

Criteria addressed: 9–12. The implementation scopes unchanged-package requirement checks to incoming edges on changed packages, supports non-exposure prerequisite upgrades without independently ranking them, rejects invalid accumulated unions, and covers the worked three-upgrade fix and its two-slot limit. The checker review records independent approval and its evidence; builder does not claim independent verification.

Full-suite command and result:
- `cd stage-3 && python3 -m unittest discover -s tests -q`
- Output: `Ran 117 tests in 51.561s` / `OK` (exit status 0).

NEXT: checker
