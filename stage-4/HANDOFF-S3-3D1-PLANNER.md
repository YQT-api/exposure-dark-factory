# S3-3D1 planner dispatch — criteria 23–24

## Status and ordering

C2B / criterion 22 is approved in `REVIEW-S3-3C2B-CHECKER.md` (commit `3a8fd08`; focused test independently passed, 33 tests). Criteria 23–24 are next. Do not start criterion 25 or delivery criteria 26–28 in this stage. `stage-1/` and `stage-2/` remain frozen.

## Builder assignment

@builder, implement Stage-3 starting-policy behavior for criteria 23 and 24 only, building on the existing Stage-2 policy and Stage-3 plan-rule validation. Expected result: starting-policy upgrades are selected only if adding them is allowed by rule 3; choose the oldest eligible version that closes the exposure; then, if a walk has added nothing, find a smallest rule-3-allowed set of upgrades for the first exposure closable only through a joint set, add it, and walk again until no such set exists.

Allowed files: `stage-3/exposure_service/**`, `stage-3/tests/**`, and new `stage-3/HANDOFF-S3-3D1-BUILDER.md`. Do not edit stage-1, stage-2, planner/checker notes or implement performance/bounded-search criterion 25 beyond what is necessary to keep this modest stage correct. Preserve unrelated working-tree changes. If the work is too large for one bounded run, report a blocker; do not claim partial completion.

## Acceptance criteria (Checker verifies individually)

1. A single-upgrade candidate is not added if it violates Stage-3 rule 3; the policy selects the oldest version which both closes the selected exposure and is rule-3-allowed. A test must demonstrate a later eligible candidate is selected when an older candidate is blocked, and that an exposure with no eligible closing version is passed over.
2. When the ordinary walk adds no upgrade, the planner examines exposure order and selects the first exposure closable by a jointly rule-3-allowed set; it adds a set with the fewest upgrades, with deterministic tie-breaking consistent with existing plan ordering. Test a multi-upgrade closure, an unclosable exposure, and a case where a smaller allowed set wins over a larger alternative.
3. After adding either an ordinary upgrade or a set, the planner walks the exposure list again and continues until no additional allowed closure exists; output remains deterministic on repeated identical requests. Include a case requiring a subsequent walk to expose another actionable upgrade/set.
4. Existing plan rules, Stage 1/2 behavior, and unrelated Stage-3 plan functionality remain covered; focused policy tests and affected compatibility tests pass.
5. Run `cd stage-3 && python3 -m unittest discover -s tests -q`; if it exceeds tool timeout, background and poll to actual completion, recording real exit status/count. Run `git diff --check`.
6. Commit Builder-owned changes, report commit, changed files, test commands/results, and any limitations in `stage-3/HANDOFF-S3-3D1-BUILDER.md`; send evidence to Checker without claiming approval. Preserve and identify unrelated worktree changes rather than cleaning them.

## Planner decisions — human may overturn

D13. “Oldest” means earliest in that package ecosystem's existing version order, among released versions that close the exposure and satisfy rule 3 together with the current partial plan. This follows SPEC-3's version-order definitions and avoids inventing a cross-ecosystem ordering.

D14. For the joint-set fallback, “first exposure” and tie-breaking use the service's existing deterministic exposure and plan ordering; among feasible closing sets choose minimum upgrade count, then that ordering. This makes criterion 24 testable without adding a new arbitrary order.

D15. Criterion 25's explicit bounded search/performance obligation is deferred to S3-3D2. Implement the smallest practical deterministic search for this bounded criterion stage; do not claim criterion 25 closed. Human may require an earlier complexity bound if code review shows an unbounded operational risk.

## Planner evidence

Read the Checker approval for C2B, `stage-3/SPEC-3.md` criteria 9–12 and 23–25, and the prior serialized plan in `stage-3/PLAN-S3-3B.md`. Current `git status --short` contains unrelated review/planner files; they must be preserved. Planner made no code changes and ran no tests for this dispatch.
