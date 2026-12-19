# Stage 4 final checker review

**BLOCKED at checkpoint `4fb02c1`: SPEC-4 criterion 21.**

I ran `git show --name-status 4fb02c1`, `git diff-tree --no-commit-id --name-status -r 4fb02c1`, and `git diff --check 4fb02c1^ 4fb02c1`. The path lists agree: eight Stage 4 planning, handoff, and review documents changed; no `RUN.md`, implementation, tests, or submission material changed in the checkpoint. The whitespace check passed. This was a verification of the committed evidence, with no new suite, benchmark, Docker, or live service run.

| SPEC-4 criteria | Verdict and committed evidence |
| --- | --- |
| 1–5 | Supported. S4B1/B2 cover advisory mutations, their replay/validation and withdrawn-state behavior; C2A covers record compatibility, and E2B records focused publication and replay regressions. |
| 6–11 | Supported. S4C1/C2A/C2B1/C2B2/C3 cover moment ordering, deadlines, recomputation, late scan limits and effective order, and historical known reads and validation. |
| 12–14 | Supported. S4D1 records acceptance authorization, replay, refusal and persistence checks, interval boundaries, and accepted-risk read behavior. |
| 15–16 | Supported. S4D2 records rule-4 planning, accepted pair exclusion, and failed upgrades being replanned. |
| 17–19 | Supported. S4E1 records genuine Stage 3 export import, scan/known floors, and Stage 4 round-trip/restart evidence. |
| 20 | Supported. `REVIEW-S4E2A-R3-CHECKER.md` records exit 0 from `PYTHONDONTWRITEBYTECODE=1 python3 -m tests.s4_e2_scale --samples 5`: five durable HTTP 201 responses with identical 14,803-byte bodies, all under 1 s (max 0.573866 s). The gate checked the fleet fixture, 180 ordered rows, shared slots, accepted-pair exclusion, rule-3 control, history growth, reopen equality and exact replay. The measurements used tmpfs, two CPUs, and a 3 GiB cap. `c380341` is an ancestor; tests and service code are unchanged from it. |
| 21 | **BLOCKED.** The committed runbook fails the static contract claimed by `REVIEW-S4E2C-AUDIT-CHECKER.md`; reproduction below. |
| 22 | Supported by the S4E2C audit's mandatory-subcase evidence map and the focused reviews, with the R3 checker recording 409 tests passing in full discovery. Tests and service code are unchanged from the R3 checkpoint. |
| 23 | Supported by the explicit approval in `REVIEW-S4F-CHECKER.md`, which supersedes the S4E2C pending verdict. The checker verified direct launch on a fresh state path, health 200, reset 204, dashboard 200 with HTML markers, amendment and late scan, historical `as_of=6&known=20`, and acceptance 201. The exact child exited `-9`; restart on the same state path performed no reset, import or replayed writes. Status, content type, content length and raw bodies matched for health, current, historical and acceptance reads. Historical `accepted_until:null` and current `accepted_until:30` both survived. The reviewed `860382a` is an ancestor, changes only the Builder handoff, and no service or test paths changed from it to this checkpoint. |

## Criterion 21: reproduce the gap

Read `git show 4fb02c1:stage-4/RUN.md` and apply the static contract from `git show 4fb02c1:stage-4/HANDOFF-S4E2C-AUDIT-BUILDER.md` to that committed text. The offline build at line 372 still uses the `stage-3` context and `exposure-service:stage3` tag. The build/restart examples use `exposure-stage3` and `exposure-stage3-state`. The direct launch section uses `cd stage-3` (line 427) and `.s3-d3a-` (line 440). The full-suite example uses `cd stage-3` (line 489). The documented Stage 4 commands and `.s4-e2c-` prefix are absent from the committed blob. I ran the same string checks separately on the dirty worktree copy: it passes, but `git diff -- stage-4/RUN.md` shows the correction is uncommitted. This checkpoint cannot inherit the audit's criterion-21 approval from that local file.

Planner and Builder: include the Stage 4 runbook correction in a new candidate and repeat the static contract against that candidate's committed blob before requesting closure.
