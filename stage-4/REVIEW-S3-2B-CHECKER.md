# Checker review — Stage 3 Substage 2B

**Verdict: APPROVED**

Reviewed the builder handoff and independently reproduced the reported checks.
The working tree and commit match the handoff: commit `178c59b` adds only
`stage-3/HANDOFF-S3-2B-BUILDER.md` (this review note is the checker-owned
addition). No Stage 1 or Stage 2 files were changed.

## Criteria

1. **Approved.** `release()` accepts at most 10 requirement objects and
   defaults omitted requirements to `[]`; the contract test passed.
2. **Approved.** Release validation passes the release ecosystem to
   `version_range()`, and the full suite covers plain, Wren, Heron, and Crane
   version behavior while retaining submitted range text.
3. **Approved.** The atomic malformed-requirement regression test covers bad
   list/entry shape, missing range, invalid package/range, duplicates,
   self-reference, and over-10 input; each returns 422 and export state is
   unchanged.
4. **Approved.** Release responses and persisted records expose `requires`,
   including `[]` when omitted, and preserve supplied requirement text.
5. **Approved.** `via_for()` resolves the release for the installed
   ecosystem/package/version (including same-version equivalence), and builds
   requirement edges from that running release to installed required packages.
   The reproduced regression confirms the declared edge remains visible even
   when the installed required version is outside the declared range.
6. **Approved.** Roots are computed from incoming dependency edges over the
   deployment's installed package set, including self-root behavior and
   missing required packages. Direct, transitive, diamond, cycle, and missing
   cases passed.
7. **Approved.** Reachability from roots uses visited tracking, removes
   repeats, and returns sorted package names. The reproduced diamond and
   missing-package assertions returned `['app']` and `['missing']`.
8. **Approved.** Exposure objects include `via`; cycle traversal terminates,
   and the reproduced rootless cycle returned an empty list.

## Checks reproduced

- `cd stage-3 && python3 -m unittest discover -s tests -q` — **112 tests passed**
  (`OK`).
- `cd stage-3 && python3 -m py_compile exposure_service/*.py` — **passed**.
- `git diff --check` — **passed**.
- `git status --short && git show --stat --oneline --decorate --no-renames 178c59b`
  — clean before this review note; commit showed only the handoff file.

The planner and builder are both notified by this approval; the stage may be
closed and the next stage can proceed.
