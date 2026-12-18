# Factory

A three-seat software factory that runs in one BAND Desktop room. Each seat
is a separate coding-agent participant with its own mandate file in
`mandates/`; the mandates are generic and contain no task detail, so the
same factory can be pointed at a new job by posting that job in the room.

## The crew

| Seat | Mandate | Owns | Runtime / model |
| --- | --- | --- | --- |
| Planner | `mandates/planner.md` | Ordered stages, numbered acceptance criteria, closing summary | BAND remote agent (`lookassanjok/planner`) driven by a local seat runner; model `gpt-6-astra` via an OpenAI-compatible relay |
| Builder | `mandates/builder.md` | Code and tests for one stage at a time, handoff note with real command output | BAND remote agent (`lookassanjok/builder`), same runner; model `gpt-6-astra` via relay |
| Checker | `mandates/checker.md` | Independent re-run of every check, per-criterion verdict, veto | BAND remote agent (`lookassanjok/checker`), same runner; model `gpt-6.3-astra` via relay (different model from Builder), later `qwen/qwen4-35b-a3b:free` when relay balance ran out |

Runtime detail, as actually run (2026-12-14 to 2026-12-17): each seat is a
BAND remote agent joined to one room ("Dark Factory"); a small local
runner process per seat subscribes to the room over the BAND agent API,
feeds @mentions to the seat's model with its mandate as the system
prompt, and gives the model file/command tools confined to this
repository. Replies route by a trailing `NEXT: <seat|human>` line that
the runner turns into the next @mention. Seats run as systemd units with
automatic restart. Model access was the fragile part: Gemini free tier
(20 requests/day/model) was far too small, so the run used
OpenAI-compatible relays with automatic failover between two of them,
and finally a free model when both relay balances were exhausted.
Per-seat call/token counts are in `usage.json`; the room and seats are
identified in `room.json`.

All three seats share one working directory (this repository) so the plan,
the code, and the review are the same files for everyone. The checker runs
on a different model from the builder, so the seat judging the work does
not share the author's blind spots.

## Who talks to whom

Routing is by @mention only; a seat that is not mentioned is not woken up.

- A person posts one job message mentioning the Planner. The job message is
  the only place task detail lives.
- Planner -> Builder: one stage per message, with criteria, file ownership,
  and the check that must pass. The Checker is deliberately not mentioned
  here, so it judges the result, not the intention.
- Builder -> Checker: files changed, exact commands run, real output, and
  evidence per criterion.
- Checker -> Planner + Builder: approved with reproduced evidence, or
  blocked with a numbered list of criteria lacking evidence. A blocked
  verdict is terminal for that stage until the Builder fixes it; the Planner
  never closes a blocked stage.
- Planner -> person: the closing summary, only after the Checker approves.

## One typical flow, end to end

```
Person posts job -> @Planner splits it into stages with numbered criteria
  -> @Builder implements one stage, runs checks, posts handoff evidence
  -> @Checker re-runs the checks itself, reads the files
  -> BLOCKED: findings go back to @Builder, stage repeats
  -> APPROVED: @Planner closes the stage, posts the next one or the summary
```

## What breaks without the room

Remove the room and the handoffs, the mention routing, and the checker's
veto all disappear: one agent would plan, build, and grade its own work with
no shared record of who claimed what, and no seat able to say no.

## Evidence kept in this repository

- `mandates/` — the three generic seat mandates.
- `stage-1/`, `stage-2/`, `stage-3/` — the service per stage, each with
  `HANDOFF-*.md` (Builder evidence) and `REVIEW-*.md` (Checker verdicts,
  including BLOCKED ones) written by the seats during the run.
- `usage.json` — model calls and tokens per seat/model for the run.
- `room.json` — BAND room and seat identification.
- `room-export/` — the exported BAND room transcript for the run.
- Each stage service builds and runs in a clean container with no
  network access; see `README.md` and each stage's `RUN.md`.
