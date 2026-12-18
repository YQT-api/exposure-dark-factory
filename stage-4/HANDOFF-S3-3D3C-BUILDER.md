# S3-3D3C Builder handoff — criterion 28 live delivery exercise

Candidate: `d4c77e9` (starting HEAD `deab89a`, Planner dispatch only above the candidate). This exercise launches the service directly, not through Docker or a test harness. Criterion 28 remains pending Checker's independent rerun and verdict.

## Reproduction

Run from the repository root in an isolated development environment (the module binds `0.0.0.0`; all requests below go to `127.0.0.1`). The only credentials are disposable fixture tokens. The script selects a free non-default port, creates a fresh state path, and keeps complete decoded captures in memory. It does not import, edit, or replay state. The outer temporary-directory context removes state even on assertion failure; the child cleanup runs before directory removal.

```sh
cd stage-3
python3 -B -E - <<'PY'
import http.client
import itertools
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

print(sys.version.splitlines()[0], flush=True)
with socket.socket() as probe:
    probe.bind(("0.0.0.0", 0))
    port = probe.getsockname()[1]
assert port != 8080
keys = itertools.count(1)


def request(method, path, payload=None, token=None):
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    data = None
    if payload is not None:
        data = json.dumps(payload)
        headers.update({"Content-Type": "application/json",
                        "Idempotency-Key": f"d3c-{next(keys)}"})
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request(method, path, body=data, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        return response.status, response.getheader("Content-Type"), raw
    finally:
        conn.close()


def api(method, path, status, payload=None, token=None):
    code, _, raw = request(method, path, payload, token)
    body = json.loads(raw) if raw else None
    print(f"{method} {path} -> {code} {json.dumps(body, sort_keys=True)}", flush=True)
    assert code == status, (method, path, status, code, body)
    return code, body


def health(child):
    deadline = time.monotonic() + 10
    while True:
        assert child.poll() is None, (child.pid, child.returncode)
        try:
            result = api("GET", "/health", 200)
        except (ConnectionRefusedError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
        else:
            assert child.poll() is None and result == (200, {"status": "ok"})
            return


def expected(via):
    return (200, {"exposures": [{"deployment_id": "dep", "advisory_id": "ADV-D3C",
            "package": "lib", "version": "1.0.0", "ecosystem": "plain",
            "opened_day": 1, "fix_by": 8, "via": [via], "exploited": False,
            "overdue": False}], "has_more": False})


scratch = tempfile.TemporaryDirectory(prefix=".d3c-", dir=Path.cwd())
try:
    with scratch as tmp:
        state = Path(tmp) / "state.json"
        assert not state.exists()
        env = dict(os.environ, PORT=str(port), STATE_PATH=str(state),
                   PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)

        def launch(phase):
            child = subprocess.Popen([sys.executable, "-m", "exposure_service"], env=env)
            print(f"{phase}: PID={child.pid} PORT={port} STATE_PATH={state} "
                  f"{sys.executable} -m exposure_service", flush=True)
            return child

        proc = None
        try:
            proc = launch("initial")
            health(proc)
            reset = {"teams": [{"team_id": "alpha", "token": "d3c-team"}],
                     "deployments": [{"deployment_id": "dep", "team_id": "alpha",
                                      "criticality": 5, "windows": [0, 6]}],
                     "feed_token": "d3c-feed", "scanner_token": "d3c-scan",
                     "ops_token": "d3c-ops"}
            assert api("POST", "/_test/reset", 204, reset) == (204, None)
            code, content_type, raw = request("GET", "/dashboard")
            html = raw.decode("utf-8")
            markers = all(marker in html for marker in (
                "<!doctype html>", '<html lang="en">', "<title>Exposure Operations</title>"))
            print(f"GET /dashboard -> {code} Content-Type={content_type!r} "
                  f"bytes={len(raw)} html_markers={markers}", flush=True)
            assert code == 200 and content_type.split(";", 1)[0] == "text/html" and markers

            lib = {"package": "lib", "version": "1.0.0"}
            app = {"package": "app", "version": "1.0.0"}
            requires = [{"package": "lib", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]
            api("POST", "/releases", 201, dict(lib, day=1), "d3c-feed")
            _, released = api("POST", "/releases", 201, dict(app, day=1, requires=requires), "d3c-feed")
            assert released["release"]["requires"] == requires
            api("POST", "/advisories", 201, {"advisory_id": "ADV-D3C", "package": "lib",
                "severity": 90, "likelihood": 5, "day": 1,
                "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "d3c-feed")
            scan = "/deployments/dep/scans"
            current, historical = "/exposures", "/exposures?as_of=1"

            def exposures(path):
                return api("GET", path, 200, token="d3c-ops")

            api("POST", scan, 200, {"day": 1, "packages": [app, lib]}, "d3c-scan")
            day_one = exposures(current)
            assert day_one == expected("app"), day_one
            api("POST", scan, 200, {"day": 2, "packages": [lib]}, "d3c-scan")
            before_current = exposures(current)
            before_historical = exposures(historical)
            assert before_current == expected("lib"), before_current
            assert before_historical == day_one and before_historical != before_current
            assert state.is_file() and state.stat().st_size > 0

            assert proc.poll() is None
            proc.send_signal(signal.SIGKILL)
            status = proc.wait(timeout=5)
            print(f"SIGKILL PID={proc.pid} wait returncode={status}", flush=True)
            assert status == -signal.SIGKILL
            proc = launch("restart")
            health(proc)
            # No POSTs or other writes after restart.
            after_current = exposures(current)
            after_historical = exposures(historical)
            assert after_current == before_current, (after_current, before_current)
            assert after_historical == before_historical, (after_historical, before_historical)
            print("Complete status and decoded body match both pre-kill captures", flush=True)
        finally:
            if proc is not None:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    status = proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    status = proc.wait(timeout=5)
                print(f"Cleanup reaped PID={proc.pid} returncode={status}", flush=True)
finally:
    removed = not Path(scratch.name).exists()
    print(f"temporary_directory_removed={removed}", flush=True)
    assert removed
PY
```

## Observed run

The shell block above exited `0` with Python `3.12.3` (`/usr/bin/python3`). Both launches used port `35895` and `/home/hatch/workspace/dark-factory/stage-3/.d3c-gt3umjwq/state.json`.

| Phase | Observed result |
| --- | --- |
| Initial launch / PID `39379` | `GET /health` → `200 {"status":"ok"}` |
| Reset | `POST /_test/reset` → `204`, empty body |
| Dashboard | `GET /dashboard` → `200`, `text/html; charset=utf-8`, 7437 bytes; doctype, `<html lang="en">`, and `<title>Exposure Operations</title>` present |
| Release setup | Both `POST /releases` → `201`; `lib@1.0.0` returned `requires: []`; `app@1.0.0` returned `requires: [{"package":"lib","range":{"introduced":"1.0.0","fixed":"2.0.0"}}]` |
| Advisory setup | `POST /advisories` → `201`, `ADV-D3C` for `plain/lib`, published day `1`, severity `90`, likelihood `5`, `exploited_day: null`, affected below `2.0.0` |
| Day 1 scan and read | `POST /deployments/dep/scans` → `200`, `last_scan_day: 1`, `app` and `lib` installed at `1.0.0`; `GET /exposures` → `200`, body H below |
| Day 2 scan and reads | Same scan endpoint → `200`, `last_scan_day: 2`, only `lib@1.0.0`; `GET /exposures` → `200`, body C; `GET /exposures?as_of=1` → `200`, body H |
| Crash / restart | SIGKILL sent to PID `39379`; `wait()` returned `-9`. Fresh PID `39396`, same port and state path; `GET /health` → `200 {"status":"ok"}` |
| Post-restart reads | With no writes, current → `200`, body C, and `as_of=1` → `200`, body H. Both full `(status, decoded body)` equality assertions passed against their respective pre-kill captures. |
| Cleanup | Restarted PID `39396` reaped with `-15` (SIGTERM); `temporary_directory_removed=True`. A subsequent `test ! -e stage-3/.d3c-gt3umjwq` and `kill -0` probes confirmed the directory was gone and neither child PID was present. |

H — complete day-1 live and historical body (before and after restart):

```json
{"exposures":[{"advisory_id":"ADV-D3C","deployment_id":"dep","ecosystem":"plain","exploited":false,"fix_by":8,"opened_day":1,"overdue":false,"package":"lib","version":"1.0.0","via":["app"]}],"has_more":false}
```

C — complete day-2 current body (before and after restart):

```json
{"exposures":[{"advisory_id":"ADV-D3C","deployment_id":"dep","ecosystem":"plain","exploited":false,"fix_by":8,"opened_day":1,"overdue":false,"package":"lib","version":"1.0.0","via":["lib"]}],"has_more":false}
```

Scope verification: `git diff --check`, `git diff --cached --check`, and `git diff --check d4c77e9..HEAD`; inspect `git diff --name-status d4c77e9..HEAD` and `git show --format= --name-status HEAD`. Baseline porcelain status and tracked diff were checked unchanged apart from this handoff. No runtime, test, or configuration files changed.

**Checker:** Independently run the reproduction and record an explicit criterion 28 verdict in `REVIEW-S3-3D3C-CHECKER.md`. Stage 3 remains open until Checker verifies this gate.
