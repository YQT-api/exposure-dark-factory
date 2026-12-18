# S3-3D1 resume plan — split criteria 23–24

## Why the previous run was blocked

The attempted all-at-once change mixed three independent behaviors and broke compatibility: (a) ordinary candidate choice, (b) rule-3 validation against a partial plan, and (c) joint closure search. In particular, a joint closure may need a prerequisite package that has no exposure of its own, so deriving the search universe only from exposed packages is incomplete. The reverted attempt made no implementation changes; unrelated worktree files remain untouched.

This stage is now serialized into two Builder runs. Both runs own the same implementation file, so D1A must be checked and approved before D1B starts.

## Planner decisions — human may overturn

D16. Preserve the existing selector's exposure/candidate ranking and output ordering as the compatibility baseline. “Oldest” applies only after selecting an exposure: scan that package's released versions in ecosystem version order and choose the first version that closes that exposure and passes rule 3 with the already selected partial plan. Do not replace the existing risk/exposure ordering with package-name ordering.

D17. Treat a plan as a per-deployment partial set while testing rule 3. A candidate is allowed only if the combined post-upgrade state for that deployment satisfies both requirements of upgraded releases and requirements on upgraded packages, including requirements whose target package has no exposure. A package absent from the deployment cannot be added as an upgrade; a missing release/requirement remains invalid rather than being silently ignored.

D18. The joint fallback must derive options from all released upgrade targets for packages installed on the selected deployment, not only from packages having an exposure. Search combinations by increasing upgrade count, with the service's existing deterministic candidate/exposure order as tie-break; use a fixed candidate cap and slot bound. This is the modest bounded implementation for criterion 24; criterion 25 remains deferred to D2.

D19. “Walk again” means recompute exposures/candidates from the unchanged input state plus the accumulated planned upgrades, not mutate the service's fleet. An ordinary addition restarts ordinary exposure selection. Only when a complete ordinary walk adds nothing may the first jointly closable exposure be selected; after adding that set, restart the whole walk. Never add an invalid partial set.

---

# S3-3D1A — ordinary rule-3 selection (criterion 23 and part of 24)

@builder, implement only the ordinary starting-policy path and its tests. Build on the current `stage-3/exposure_service/planning.py`; do not attempt the joint fallback in this run.

**Expected result:** for the existing exposure/candidate ordering, each ordinary selection chooses the oldest released version that closes the selected exposure and is valid when combined with the already selected upgrades for that deployment. Rule-3-blocked older versions are skipped; exposures with no valid closing version are skipped. Selection is repeated as required by the existing starting-policy walk, without mutating state. Preserve Stage 1/2 scoring, slot semantics, shared ecosystem behavior, and deterministic output unless a test demonstrates the criterion-23 correction.

**Allowed files:** `stage-3/exposure_service/planning.py`, affected/new tests under `stage-3/tests/`, and new `stage-3/HANDOFF-S3-3D1A-BUILDER.md` only. Do not edit stage-1/, stage-2/, planner/checker notes, or delivery code.

**Acceptance criteria:**
1. A focused test proves an older closing version blocked by rule 3 is skipped in favor of the next eligible version, and an exposure with no eligible closing version is passed over.
2. A focused compatibility test proves ordinary Stage-1/2 selection and existing plan ordering remain unchanged where rule 3 does not block them.
3. Repeated identical requests produce byte-identical/deterministically equal upgrade output; no input state is mutated by selection.
4. `cd stage-3 && python3 -m unittest discover -s tests -q` passes, and `git diff --check` passes.
5. Commit only this substage and report commit, changed files, exact commands/results, and limitations in the Builder handoff. Do not claim criteria approved. Preserve unrelated worktree changes.

**Checker check:** independently run the focused tests, the exact full-suite command, and `git diff --check`; inspect that no joint-fallback implementation is being claimed or required for D1A. On approval, Planner dispatches D1B.

---

# S3-3D1B — joint fallback and iterative walk (criterion 24)

@builder, after D1A Checker approval, implement the joint fallback and complete the iterative starting-policy behavior. Do not reopen unrelated history/import work.

**Expected result:** after a full ordinary walk adds nothing, inspect exposures in existing deterministic order. Select the first exposure closable by a jointly rule-3-allowed set for that deployment; choose the fewest upgrades, then existing deterministic plan ordering. Build the option universe from installed packages and released versions, including prerequisite packages that have no exposure. Add the complete set atomically, restart the walk, and stop only when neither ordinary upgrade nor joint set exists.

**Allowed files:** `stage-3/exposure_service/planning.py`, affected/new tests under `stage-3/tests/`, and new `stage-3/HANDOFF-S3-3D1B-BUILDER.md` only. Preserve unrelated worktree changes.

**Acceptance criteria:**
1. A focused test covers a multi-upgrade closure where the prerequisite package has no exposure of its own; the complete set is selected and every combined requirement holds.
2. A focused test covers an unclosable first exposure followed by a closable later exposure, proving exposure order is respected; another proves a smaller allowed set wins over a larger alternative.
3. A focused test proves an ordinary addition or joint addition causes a subsequent walk that exposes/selects another action, and the selector stops when no allowed closure remains.
4. Existing rule-3 blocking, Stage 1/2 compatibility, deterministic replay, and slot behavior remain passing; no invalid union is returned.
5. Run `cd stage-3 && python3 -m unittest discover -s tests -q` and `git diff --check`; record actual results in the handoff.
6. Commit D1B-owned changes and report commit/files/tests/limitations. Checker, not Builder, decides approval. Criterion 25's broader performance audit remains S3-3D2.

**Checker check:** verify each criterion separately with focused tests plus the full suite, inspect prerequisite-without-exposure coverage and deterministic bounded search, then write the review. If blocked, return this D1B stage with concrete failing evidence; do not close it.
