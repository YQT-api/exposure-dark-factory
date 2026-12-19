# Exposure: a three-seat BAND factory that checks its own work

Dark Factory Hackathon (Starfield Labs x BAND) — submission presentation.
Team: Dark Factory Solo YQT (one human, three agent seats).

One line: three BAND seats — Planner, Builder, Checker — built Exposure,
a fleet patch-planning backend, in numbered criteria with independent
re-runs and a Checker veto. All four stages complete and
Checker-approved. The veto caught a real regression before it shipped.

```
            job (one message)
                  |
                  v
   +----------+  criteria   +----------+  handoff+evidence  +----------+
   | PLANNER  | ----------> | BUILDER  | -----------------> | CHECKER  |
   +----------+             +----------+                    +----------+
        ^                        ^                               |
        |                        |      BLOCKED (veto)           |
        |                        +-------------------------------+
        |      closing summary, only after APPROVED
        +-----------------------------------------------------------+
```

## 1. Factory design

- **One BAND room, three remote-agent seats.** Each seat is a separate
  BAND participant with its own mandate file (`mandates/planner.md`,
  `builder.md`, `checker.md`). The mandates are generic — no task detail —
  so the same factory takes a new job by posting that job in the room.
  `check_mandates.py` verifies the mandates stay generic.
- **@mention routing only.** A seat that is not mentioned is not woken.
  The human posts one job message mentioning the Planner; that message is
  the only place task detail lives. Planner assigns one substage to the
  Builder with numbered acceptance criteria, file ownership, and the
  check that must pass. The Checker is deliberately not mentioned at
  assignment time, so it judges the result, not the intention.
- **Shared repository as shared memory.** All seats work in one repo.
  The plan, the code, the handoffs, and the reviews are the same files
  for everyone; nothing important lives only in chat history (which
  truncates — the factory learned to route verdicts through
  HANDOFF/REVIEW files when room history dropped them).
- **Checker independence.** The Checker started on a different model from
  the Builder (`gpt-6.3-astra` vs `gpt-6-astra` on the relays; all seats
  later converged on the same model during the free/relay legs, when
  independence rested on mandate, separate context, and re-running), and
  re-runs every
  check itself, reads the diff, and gives a per-criterion verdict.
  BLOCKED is terminal for that substage until the Builder fixes it; the
  Planner never closes a blocked stage. The closing summary to the human
  happens only after APPROVED.
- **Runtime, as actually run.** A small local runner per seat subscribes
  to the room over the BAND agent API, feeds mentions to the seat's model
  with its mandate as system prompt, and exposes file/command tools
  confined to the repo. Replies end with `NEXT: <seat|human>`, converted
  into the next mention. Seats run as systemd units with auto-restart —
  which mattered: the VM was replaced repeatedly mid-run and the factory
  recovered each time from repo state alone.

## 2. How the work got done

Exposure was built substage by substage, each with numbered acceptance
criteria distilled from the stage spec:

1. Planner posts criteria + ownership + the exact check.
2. Builder implements, runs the tests, commits, and posts a handoff with
   files changed, exact commands, and real output (also saved as
   `HANDOFF-*.md` in the stage folder).
3. Checker independently re-runs focused and full suites, probes edge
   cases the Builder did not test, and writes `REVIEW-*.md` with
   APPROVED or BLOCKED per criterion.
4. BLOCKED goes back to the Builder with concrete findings; the loop
   repeats until APPROVED. Only then does the Planner close the substage
   and assign the next.

The repo keeps all of this unedited, including the failures: lost work
recovered after a bad rollback (Stage 1), a checkpoint blocked on five
failing persistence tests, vacuous-test findings, missing-evidence
blocks. That paper trail is the factory's main claim: you can audit who
claimed what, and who said no.

## 3. Cost

Counted from the seat runner's per-call usage log (`usage.json`):

| Seat | Calls | Total tokens |
| --- | ---: | ---: |
| Planner | 1,372 | 18,596,470 |
| Builder | 2,770 | 53,620,772 |
| Checker | 1,420 | 23,488,554 |
| **Logged total** | **5,562** | **95,705,796** |

Counting basis, honestly: final log covers 2026-12-15 00:16 to
2026-12-19 01:23 (UTC timestamps as logged). An earlier segment
(2026-12-14 evening to 2026-12-15 morning) was lost in a VM reset and
was recorded at the time as roughly 5.52M tokens not in the table, so
the true total is about 101.2M tokens. Prompt tokens dominate (93.0M
of the logged 95.7M) because relay providers add fixed prompt overhead
and Builder turns carry large file context; completion was only 2.66M.

No per-token dollar figure is claimed: model access was prepaid
OpenAI-compatible relays (automatic failover between them) plus a free
model during the supply outage. Gemini's free tier (20 requests/day/model) was tested
first and was nowhere near enough — one seat turn is several requests.

## 4. A bad result the factory caught

**S3-3D1A, Stage 3, commit `f404b05`** — evidence:
`stage-3/REVIEW-S3-3D1A-CHECKER.md`.

The Builder added dependency-aware selection (rule 3) to ordinary patch
planning. Its own two new focused tests passed, and the handoff said so.
The Checker re-ran the older planning suites the Builder had not run —
18 tests, **5 failures**. Ordinary selection had regressed: with releases
2.0.0 and 10.0.0 available it picked **10.0.0** instead of the oldest
eligible 2.0.0 (raw string sorting), a shared-slot plan returned 0
upgrades instead of 3, a daily-slot loss figure came out 980 instead of 340.
The Checker proved it was a regression by loading the parent
commit's `planning.py` in memory: all 18 passed there.

Verdict: **BLOCKED**, with a minimal reproduction and the exact helper
lines at fault. No Planner override, no quiet merge — D1B does not start
until ordinary selection is retested against mandatory prior upgrades,
multi-item compatibility, and the full suite. That is the veto doing
exactly the job it exists for: the author’s own tests were green, and
the work still did not ship.

## 5. Stage reached

- **Stage 1 — complete, Checker-approved** (42 tests). Deployments,
  releases, advisories, scans, exposures with fix-by days, daily patch
  plan, retries/idempotent replay, state export/import, Docker delivery.
- **Stage 2 — complete, Checker-approved** (108 tests). Four ecosystems
  (plain / wren / heron / crane) each with its own version ordering
  (including wren's numeric-prerelease-is-newer rule, opposite of
  semver), slot-sharing upgrade plans, yanks, freezes, Stage 1 state
  import, browser operations dashboard.
- **Stage 3 — complete, Checker-approved** (319 tests). Dependencies
  between releases, top-level packages behind an exposure (`via`),
  historical `as_of` reads. All 28 criteria approved, including the
  D1A fix after the BLOCKED verdict above.
- **Stage 4 — complete, Checker-approved** (409 tests). Amended and
  withdrawn advisories, late scans with effective publication, accepted
  risk, failed-upgrade replanning, durable moments, historical
  known-reads. All 23 criteria approved and committed. The fleet-scale
  gate reproduced five durable HTTP responses in at most 0.574 s each,
  inside the 1 s/request budget — after an earlier attempt measured
  over 2 s and the Checker blocked it until the selector was fixed.

All four stages are submitted complete.

## 6. What broke, honestly

The factory's single point of failure was model supply, not coordination.
Mid-Stage-3 both relay balances hit zero (403 INSUFFICIENT_BALANCE), and
the free fallback models were then delisted by their provider on
2026-12-17; all three seats stopped with D1A mid-fix. Supply was
restored through new relays with automatic failover and a lean-context
protocol — one of those relays later ran low and a final third relay
carried Stage 4 to completion — but a dark factory that cannot buy
tokens is just a dark room.

What we would change next time:

- **Budget as a factory input**: per-substage token caps in the Planner's
  assignment, and a hard stop-and-report when a substage burns past its
  cap (one Stage 2 Builder turn burned ~500k tokens with no commit
  before this was capped by instruction).
- **Leaner Builder context**: prompt tokens were 97% of spend; sending
  diffs and targeted file slices instead of whole files would cut cost
  several-fold.
- **Two independent model suppliers minimum, checked before kick-off**,
  with balances monitored like any other dependency — the Checker
  already runs a different model; the supply chain should be just as
  separated.
- **Commit-per-substage from minute one** (adopted after the Stage 1
  rollback incident) and verdicts in files, not only in room history
  (adopted after history truncation caused missing-verdict loops).

The coordination design held up: across VM replacements, relay outages,
and truncated room history, the seats recovered from repo state, kept
criteria numbered, and never closed a blocked stage. The lesson is that
a factory is only as autonomous as its least autonomous input.
