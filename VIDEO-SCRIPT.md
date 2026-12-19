# Demo video script (≤5 minutes, YouTube)

Official requirements: show the BAND room, one seat handoff, and the
result. Record screen only (no face needed). Keep execution events on in
the room view so tool calls/results are visible. Total target 4:30–5:00;
if a segment runs long, trim segment 5 first.

Before recording, have open in tabs/windows:
1. BAND room "Dark Factory" (app.band.ai), scrolled to a Planner
   assignment + Builder handoff + Checker verdict sequence.
2. `stage-3/REVIEW-S3-3D1A-CHECKER.md` in an editor.
3. Terminal in `stage-2/` ready to launch the service.
4. Repo root file listing / GitHub repo page.
5. `usage.json` and `FACTORY.md`.

---

## 0:00–0:40 — The room (requirement: BAND room)

Show: BAND room "Dark Factory", three seats visible
(lookassanjok/planner, /builder, /checker) plus the human owner.

Say: "This is Exposure, built for the Dark Factory Hackathon by three
agent seats in one BAND room — Planner, Builder, Checker. I posted one
job message; everything after that was the seats handing work to each
other by @mention. Nobody closes a stage until the Checker re-runs the
checks and approves. The Checker can say no, and it did."

## 0:40–1:40 — One real handoff (requirement: seat handoff)

Show: scroll the room to a Planner assignment with numbered criteria,
then the Builder handoff reply with commands and real output, then the
Checker verdict. Alternatively open the matching `HANDOFF-*.md` /
`REVIEW-*.md` pair in `stage-2/` side by side.

Say: "Here's one substage end to end. The Planner assigns numbered
acceptance criteria and file ownership — note the Checker isn't
mentioned yet, so it judges the result, not the intention. The Builder
implements, commits, and hands off with the exact commands it ran and
their real output. The Checker then re-runs everything itself and gives
a per-criterion verdict. All of this is also saved as files in the repo,
unedited."

## 1:40–2:40 — The veto

Show: `stage-3/REVIEW-S3-3D1A-CHECKER.md`, highlight the 5 failures and
the 10.0.0 vs 2.0.0 line.

Say: "This is the moment the factory earned its keep. In Stage 3 the
Builder added dependency-aware selection; its own new tests passed. The
Checker re-ran the older planning suites — 18 tests, 5 failures.
Ordinary selection now picked version 10.0.0 instead of 2.0.0. The
Checker proved it was a regression by loading the parent commit in
memory, where all 18 passed, and blocked the substage with a minimal
reproduction. No override. The stage only closed after the fix was re-verified."

## 2:40–3:40 — The result (requirement: result)

Show: terminal — launch Stage 2 and hit it:

```sh
cd stage-2
PORT=8080 STATE_PATH="$PWD/state.json" python3 -m exposure_service &
curl -fsS http://127.0.0.1:8080/health
python3 -m unittest discover -s tests -q   # 108 tests
```

Then open the dashboard in a browser (`http://127.0.0.1:8080/dashboard`
per stage-2 RUN.md route) and show exposures / patch plan output.

Say: "The result is Exposure, a fleet patch-planning backend — Python
standard library only, no network at runtime. Stage 1 covers
deployments, advisories, exposures and the daily patch plan; Stage 2
adds four package ecosystems with their own version orderings,
slot-sharing upgrades, yanks, freezes, and this operations dashboard.
Stage 3 adds release dependencies and historical reads. Stage 4 adds
amended and withdrawn advisories, late scans, accepted risk and
failed-upgrade replanning — all 23 criteria Checker-approved, 409
tests, and the fleet-scale gate answers in under 0.6 seconds."

## 3:40–4:30 — Repo and cost

Show: repo layout (FACTORY.md, mandates/, stage-1/2/3/4), then usage.json
totals.

Say: "The mandates are generic — no task detail — so the same factory
takes a new job by posting it in the room. Cost, counted from the seat
runner's log, is in usage.json — refresh the spoken numbers from that
file on recording day; prompt tokens dominate the spend."

## 4:30–5:00 — Close

Show: room again, or title slide / README header.

Say: "All four stages complete and Checker-approved. What nearly
stopped the factory wasn't coordination — model relay balances ran out
and the free fallback was delisted. A dark factory is only as
autonomous as its least autonomous input. Thanks for watching."

---

## Recording checklist

- [ ] Room visible with all three seats; execution events on
- [ ] One Planner -> Builder -> Checker handoff sequence shown
- [ ] REVIEW-S3-3D1A-CHECKER.md veto shown (5 failures, 10.0.0 vs 2.0.0)
- [ ] Service launched live, /health 200, dashboard or plan output shown
- [ ] Test count shown (319 stage-3 / 409 stage-4)
- [ ] Cost numbers spoken (refresh from usage.json on recording day)
- [ ] Stage reached stated honestly (all four stages complete)
- [ ] Length ≤ 5:00, uploaded to YouTube (public or unlisted per rules),
      link added to submission form and SUBMISSION.md
