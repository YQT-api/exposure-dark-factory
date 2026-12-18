# Stage 3 exposure service

The Stage 3 runtime is self-contained in `exposure_service/` and uses only the
Python 3.12 standard library. No package installation or network fetch is
needed. Run the following commands from the repository root unless stated
otherwise.

## Direct launch

```sh
cd stage-3
PORT=18765 STATE_PATH="$PWD/state.json" python3 -m exposure_service
```

In another terminal, check the public endpoints (no token required):

```sh
curl -fsS http://127.0.0.1:18765/health
curl -fsS http://127.0.0.1:18765/dashboard
```

Health returns HTTP 200 with `{"status":"ok"}`; dashboard returns HTTP 200
with HTML. Open <http://127.0.0.1:18765/dashboard> in a browser. Stop the
foreground process with Ctrl-C.

Direct defaults are `PORT=8080` and `STATE_PATH=state.json` relative to the
working directory; the server binds `0.0.0.0`. The image uses the same module
command but defaults to `/var/lib/exposure/state.json`. Both environment
variables override these defaults. Use one process per state file; shared
multi-process access is unsupported.

The state parent directory is created on startup and must be writable by the
service user. Mutations write and flush a temporary sibling, atomically replace
the state file, then fsync the parent directory. An existing state must be
readable, and directory permissions must allow sibling creation and replacement;
write permission on the file alone is insufficient. Keep durable state on
persistent storage. History is part of persisted state and grows with accepted
mutations. Do not share a live state file with another service instance.

## Offline image build and launch

Prerequisites: Docker and a **locally cached `python:3.12-slim` base image** on
the builder. Provision that base separately before going offline. The build
context is `stage-3`, and the recipe copies only `exposure_service/`, not tests,
repository state, fixtures, or logs. It performs no installs or network fetches.
Use a clean checkout for the build context: `COPY` includes any local files
inside `exposure_service/`, such as Python bytecode caches from direct runs.

```sh
docker image inspect python:3.12-slim >/dev/null
docker build --pull=false --network=none -t exposure-service:stage3 stage-3
docker volume create exposure-stage3-state
docker run -d --name exposure-stage3 -p 8080:8080 \
  -e PORT=8080 -e STATE_PATH=/var/lib/exposure/state.json \
  -v exposure-stage3-state:/var/lib/exposure exposure-service:stage3
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/dashboard
```

Public URLs are <http://127.0.0.1:8080/health> and
<http://127.0.0.1:8080/dashboard>. Wait for readiness before sending mutations.
The recipe creates user `exposure` (UID 10001), owns `/var/lib/exposure` with
that user, sets `USER exposure`, and invokes `python3 -m exposure_service`.
A fresh named volume mounted at that directory inherits its image ownership.

To recreate the container and reuse its state, remove the container and mount
the **same named volume** again. For example, this changes both the host and
container ports and keeps the previous state:

```sh
docker stop exposure-stage3
docker rm exposure-stage3
docker run -d --name exposure-stage3 -p 18080:9090 \
  -e PORT=9090 -e STATE_PATH=/var/lib/exposure/state.json \
  -v exposure-stage3-state:/var/lib/exposure exposure-service:stage3
curl -fsS http://127.0.0.1:18080/health
curl -fsS http://127.0.0.1:18080/dashboard
```

`-p HOST:CONTAINER` must target the port selected by `PORT`; `EXPOSE 8080`
is metadata and does not change the listener. To change only the host port,
use `-p 18080:8080` and keep `PORT=8080`. Removing a container does not remove
this named volume. Delete it only when intentionally discarding all state.

For a bind mount, pre-create the host directory and arrange ownership or ACLs
so container UID 10001 can read existing state and create/replace files there.
A bind mount hides the image directory's ownership; Docker does not repair its
permissions. Existing named volumes also retain their existing permissions.
A custom `STATE_PATH` must have a writable parent and must lie under a mounted
persistent directory if it should survive container removal. The non-root user
cannot create arbitrary directories elsewhere in the image filesystem.

Docker is unavailable in the D3A environment. The recipe was inspected
statically; **no image build or container run was performed here**. The commands
above are separately runnable instructions, not Docker execution evidence.

## Direct launch sanity check

From the repository root, this launches the documented module from `stage-3/`
on a free non-default port with a temporary state path, checks both public
endpoints, stops the process, and removes its temporary directory. It uses no
third-party packages. This checks the runbook launch contract only; it does not
exercise persistence across SIGKILL or satisfy criterion 28.

```sh
cd stage-3
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen

with tempfile.TemporaryDirectory(prefix=".s3-d3a-", dir=Path.cwd()) as tmp:
    state_path = str(Path(tmp) / "state.json")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert port != 8080
    env = dict(os.environ, PORT=str(port), STATE_PATH=state_path)
    print(f"launch: PORT={port} STATE_PATH={state_path} python3 -m exposure_service", flush=True)
    proc = subprocess.Popen([sys.executable, "-m", "exposure_service"], env=env)
    try:
        deadline = time.monotonic() + 10
        while True:
            if proc.poll() is not None:
                raise RuntimeError(f"service exited: {proc.returncode}")
            try:
                with urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                    health_status = response.status
                    health = json.load(response)
                break
            except (URLError, TimeoutError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)
        assert health_status == 200 and health == {"status": "ok"}
        print(f"health={health_status} body={json.dumps(health, separators=(',', ':'))}")
        with urlopen(f"http://127.0.0.1:{port}/dashboard", timeout=2) as response:
            dashboard_status = response.status
            content_type = response.headers["Content-Type"]
            html = response.read().decode("utf-8")
        assert dashboard_status == 200 and content_type.startswith("text/html")
        assert "<html" in html.lower()
        print(f"dashboard={dashboard_status} content_type={content_type} html=yes")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        print(f"process_stopped=yes returncode={proc.returncode}")
print(f"temporary_directory_removed={not Path(tmp).exists()}")
PY
```

## Tests and delivery status

Run the complete Stage 3 suite from the repository root:

```sh
cd stage-3 && python3 -m unittest discover -s tests -q
```

Keep the sibling `stage-1/` and `stage-2/` checkouts in the repository layout
for carried compatibility coverage. In particular,
`tests/test_s3_3c1_import.py` launches the unchanged sibling Stage 2 service to
obtain genuine exports; an isolated copy of `stage-3/` is sufficient for the
runtime/image, but not for this complete checkout-based test workflow. The
suite can exceed two minutes. This D3A runbook update makes no new full-suite
claim; criterion 27's coverage audit/full run and criterion 28's live exercise
remain separate delivery gates.

## Recorded Stage 3 behavior and decisions

The carried release/advisory/scan, authentication, caller-scoped idempotency,
ecosystem, slot-sharing and persistence contracts still apply. See
[SPEC-3](SPEC-3.md) and the inherited [Stage 2](../SPEC-2.md) and
[Stage 1](../SPEC.md) specifications for endpoint details. Stage 3 adds:

- **Requirements and `via`:** releases carry at most ten same-ecosystem
  requirements, defaulting to `[]`. Declared edges between installed packages
  determine top-level reachability even when a required range is not satisfied;
  cycles terminate. Every exposure, including historical ones, carries `via`.
  See the recorded [requires/via implementation](HANDOFF-S3-2B-BUILDER.md) and
  [declared-edge clarification](REVIEW-S3-2A-FOLLOWUP-CHECKER.md).
- **Historical reads and imports:** end-of-day `as_of` reconstruction uses
  durable snapshots; exploited/overdue use the requested day. See
  [D7–D8](PLAN-S3-3B.md#planner-decisions-on-s3-3b3-human-may-overturn).
  [D11](HANDOFF-S3-3C1-PLANNER.md#decision-d11--human-may-overturn) requires
  genuine Stage 2 exports for compatibility evidence, including exact replay.
  [D12](HANDOFF-S3-3C2-PLANNER.md#planner-decision-d12--human-may-overturn)
  requires refusing reads before the highest imported accepted day, preserving
  that lower bound, requirements and history through Stage 3 export/import.
- **Planning:** rule 3 validates combined post-plan requirements. Ordinary walks
  finish before restarting; after a stall, joint additions use exposure order,
  then fewest added rows, with prior rows fixed and distinct-target slot charging
  (including paid sharing at full budget). See
  [D24–D26](HANDOFF-S3-3D1B-PLANNER.md#planner-decisions-human-may-overturn).
  The joint frontier caps at four closing targets and ten helper targets:
  at most `4 * 2**10 = 4096` sets per exposure per stalled walk before pruning.
  A bounded miss moves on; it does not prove infeasibility. See the
  [work bound and measured envelope](HANDOFF-S3-3D2-BUILDER.md) and
  [D29](HANDOFF-S3-3D2-PLANNER.md). The audited sub-second results
  apply to those workloads, not arbitrary fleets, history growth or storage.
- **Packaging evidence:** [D30](HANDOFF-S3-3D3A-PLANNER.md) permits static
  inspection and direct launch in this environment; direct-process evidence
  does not establish a successful image build.
