# S3-3D3C Checker review — criterion 28

**28 — APPROVED** on candidate `d4c77e97d17cd89a0ff60be29808f05733d160fd`. I reran the live exercise at handoff revision `f0b2b0daa71a739895895ed5d2218957bad2c640`, whose runtime is unchanged from the candidate. This verdict covers criterion 28 only; it does not close Stage 3.

## Independent reproduction

From the repo root, I extracted the shell block from the committed [Builder handoff](HANDOFF-S3-3D3C-BUILDER.md) and ran it in `sh -eu`, adding an explicit raw-body assertion for the reset. This is the command used for the live run (the handoff contains the exact HTTP commands and fixture payloads):

```sh
script=$(git show f0b2b0d:stage-3/HANDOFF-S3-3D3C-BUILDER.md | awk '/^```sh$/{p=1; next} p && /^```$/{exit} p')
sh -eu -c "$(printf '%s\n' "$script" | sed '/body = json.loads(raw) if raw else None/a\    if status == 204: assert raw == b""' )"
```

The run exited `0` on Python `3.12.3` (`/usr/bin/python3`). Both launches ran `/usr/bin/python3 -m exposure_service` from `stage-3/`, with `PORT=57437`, a fresh `STATE_PATH` ending in `stage-3/.d3c-6e984m16/state.json`, localhost requests, and disposable credentials. No Docker or shared state was used.

| Check | Independently observed |
| --- | --- |
| Launch, health, reset, dashboard | PID `41391`; `GET /health` → `200 {"status":"ok"}`; `POST /_test/reset` → `204` with exactly zero body bytes; `GET /dashboard` → `200`, `text/html; charset=utf-8`, 7437 bytes, with doctype, HTML element and `Exposure Operations` title. |
| HTTP fixture setup | Both `POST /releases` → `201`. `lib@1.0.0` returned `requires: []`; `app@1.0.0` returned `requires: [{"package":"lib","range":{"introduced":"1.0.0","fixed":"2.0.0"}}]`. `POST /advisories` → `201` for `ADV-D3C` affecting `plain/lib` below `2.0.0`. |
| Dependency and history | `POST /deployments/dep/scans` → `200` on day 1 with `app` and `lib`, then `200` on day 2 with only `lib`. Day-1 `GET /exposures` → `200` with body H below. After day 2, `GET /exposures` → `200` with body C and `GET /exposures?as_of=1` → `200` with body H. Both are the same exposure, but historical `via: ["app"]` differs from current `via: ["lib"]`. |
| Crash and restart | Sent SIGKILL to PID `41391` after the writes completed; `wait()` returned `-9`. Fresh PID `41403` used the same port and state file; health again returned `200 {"status":"ok"}`. With no reset, import, or write replay, the current and historical reads each matched their own pre-kill capture in status and full decoded body. |
| Cleanup | Restarted PID `41403` was reaped with `-15`. The script verified removal of the temporary directory; a separate filesystem check and `kill -0` probes confirmed the directory was gone and neither PID remained. |

H — complete day-1 live and historical body:

```json
{"exposures":[{"advisory_id":"ADV-D3C","deployment_id":"dep","ecosystem":"plain","exploited":false,"fix_by":8,"opened_day":1,"overdue":false,"package":"lib","version":"1.0.0","via":["app"]}],"has_more":false}
```

C — complete day-2 current body:

```json
{"exposures":[{"advisory_id":"ADV-D3C","deployment_id":"dep","ecosystem":"plain","exploited":false,"fix_by":8,"opened_day":1,"overdue":false,"package":"lib","version":"1.0.0","via":["lib"]}],"has_more":false}
```

## Scope

`git diff --name-status d4c77e9..f0b2b0d` listed only the Planner dispatch and Builder handoff; `git show --format= --name-status f0b2b0d` listed only the Builder handoff. `git diff --check`, `git diff --cached --check`, and `git diff --check d4c77e9..f0b2b0d` passed. The service tree was clean and the live run left baseline porcelain status and tracked diff unchanged. The Checker changed only this review note.
