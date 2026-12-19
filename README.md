# Exposure: a three-seat BAND factory that checks its own work

Three BAND seats — **Planner**, **Builder**, **Checker** — built **Exposure**,
a fleet patch-planning backend, for the Dark Factory Hackathon
(Starfield Labs x BAND). The seats work in one BAND room, hand off by
@mention, and no stage closes until the Checker has independently re-run
the checks and approved it. The Checker has a veto, and it has used it.

## What Exposure does

Exposure tracks which software versions a fleet runs, which security
advisories those versions are exposed to, and produces one patch plan per
day under a limited number of upgrade slots. It is a Python 3.12
standard-library-only HTTP service: no package installation, no outbound
network at runtime, durable JSON state with atomic replace and idempotent
replay of accepted mutations.

## Status (final, 2026-12-19)

- **Stage 1 — complete and Checker-approved.** Deployments, releases,
  advisories, scans, exposures with fix-by days, daily patch plan,
  state export/import, Docker delivery. 42 tests.
- **Stage 2 — complete and Checker-approved.** Four package ecosystems
  (plain / wren / heron / crane) with their own version orderings,
  slot-sharing upgrades, yanks, freezes, Stage 1 state import, and a
  browser operations dashboard. 108 tests.
- **Stage 3 — complete and Checker-approved.** Release dependencies,
  top-level packages behind an exposure (`via`), and reading exposures
  as they stood on an earlier day (`as_of`). All 28 acceptance criteria
  approved; 319 tests. Along the way the Checker **BLOCKED** the D1A
  substage after catching an ordinary-selection regression the
  Builder's own tests missed (see `stage-3/REVIEW-S3-3D1A-CHECKER.md`);
  the fix was re-verified before the stage closed.
- **Stage 4 — complete and Checker-approved.** Amended/withdrawn
  advisories, late scans with effective publication, accepted risk,
  failed-upgrade replanning, durable moments and historical known-reads.
  All 23 acceptance criteria approved and committed; 409 tests. The
  fleet-scale gate (criterion 20) reproduced five durable HTTP responses
  in at most 0.574 s each, inside the 1 s/request budget.

All four stages are complete. Each stage folder is a self-contained
service graded against every suite up to its number.

## Run it

Stage 4 is the final stage (Stage 2 shown for the dashboard; every
stage folder runs the same way):

```sh
cd stage-2
PORT=8080 STATE_PATH="$PWD/state.json" python3 -m exposure_service
curl -fsS http://127.0.0.1:8080/health
```

Or with Docker (offline build, no downloads):

```sh
cd stage-2
docker build --pull=false -t exposure-service:stage2 .
docker run --rm -p 8080:8080 -v exposure-state:/var/lib/exposure \
  exposure-service:stage2
```

Stage 1 runs the same way from `stage-1/`. Each stage folder has its own
`RUN.md` with the full launch, health, and verification commands.

Run the tests:

```sh
cd stage-2 && python3 -m unittest discover -s tests -q   # 108 tests
cd stage-1 && python3 -m unittest discover -s tests -q   # 42 tests
```

## The factory

`FACTORY.md` describes the crew, the @mention routing, and the flow.
`mandates/` holds the three generic seat mandates — they contain no task
detail, so the same factory can be pointed at a new job by posting that
job in the room. Verify the mandates stay generic:

```sh
python3 check_mandates.py mandates/planner.md mandates/builder.md mandates/checker.md
```

Evidence of how the work actually went is kept in the repo, unedited:
every substage has a Builder `HANDOFF-*.md` (files changed, exact
commands, real output) and a Checker `REVIEW-*.md` (independent re-run,
per-criterion verdict, APPROVED or BLOCKED) inside its stage folder.
`usage.json` records the model-call cost; `room.json` identifies the
BAND room and seats.

## Layout

```
FACTORY.md        factory description (crew, routing, flow)
mandates/         generic seat mandates (planner / builder / checker)
stage-1/          Stage 1 service (complete): exposure_service/, tests/,
                  Dockerfile, RUN.md, HANDOFF/REVIEW evidence
stage-2/          Stage 2 service (complete): + ecosystems, slot-sharing
                  plans, yanks, freezes, dashboard
stage-3/          Stage 3 service (complete, 28 criteria approved):
                  + dependencies, via, as_of
stage-4/          Stage 4 service (complete, 23 criteria approved):
                  + amendments/withdrawals, late scans, accepted risk,
                  failed-upgrade replanning, fleet-scale gate
usage.json        model usage / cost record for the run
room.json         BAND room and seat identification
PRESENTATION.md   submission presentation (PDF source)
VIDEO-SCRIPT.md   5-minute demo video script
room-export/      exported BAND room transcript for the submitted run
```
