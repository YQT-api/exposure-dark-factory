# Stage 4 exposure service (increment 4D2)

The runtime supports advisory amendments, withdrawals and backdated exploit
flags. From `stage-4`, launch with
`PORT=18765 STATE_PATH="$PWD/state.json" python3 -m exposure_service`.
The inherited operational guide below describes the Stage 3 baseline;
complete Stage 4 delivery documentation follows in the delivery gate.

Feed `POST /advisories/{id}/amendments` accepts a nonnegative integer `day`
and at least one of `ranges` and `severity`, with no other fields. Ranges
must contain 1–10 items, validated using the advisory's original ecosystem;
severity is an integer from 0 to 100. Booleans are rejected for integers.
Omitted fields retain their values; publication identity and likelihood never
change. Success returns `200 {"advisory": {...}}` and sets `amended_day`.
Feed `POST /advisories/{id}/withdrawal` accepts exactly `{"day": <integer>}`,
returns the same response shape and sets `withdrawn_day`, preserving the
other fields. Fresh advisory responses always include both optional days,
initially `null`, including ordinary responses for imported legacy records.

All three advisory subresource mutations require an `Idempotency-Key`.
Ordering is token, permission, path existence, key/body validation,
idempotent replay/reuse, stale_time, then advisory state. Amendments,
withdrawals and exploit flags on withdrawn records return `409 withdrawn`.
For exploit flags, `withdrawn` precedes both `already_exploited` and
`before_publication` (Planner D1). On active flagged advisories,
`already_exploited` precedes `before_publication`. Refusals preserve domain
state, highest accepted day and successful history; inherited durable refusal
replay records remain supported. Validation and path errors do not reserve keys.

`POST /advisories/{id}/exploited` still accepts required `day` and optional
`since`, defaulting to day. Explicit since must be an integer in `[0, day]`;
a valid value before publication returns `409 before_publication`. Omitted
and explicit since remain distinct for idempotency comparison.

Range amendments reconcile current exposures: continuously matching pairs
keep their opening, newly matching or reopened pairs open on the amendment
day, and nonmatching pairs close. Withdrawal closes all current exposures
for that advisory and subsequent scans cannot reopen them.

`/exposures` and `/summary` use the severity in force on the day read.
The deadline is `opened_day` plus 7 days for severity 90–100, 30 for
70–89, 90 for 40–69, or 180 for 0–39. Overdue starts the day after that
deadline, so a severity amendment can put a continuous exposure into or out
of overdue. New plans use the severity on the plan day and evaluate the
overdue and exploit multipliers on each day of the scoring horizon. They
exclude withdrawn advisories and price new exposures from the plan day.

For `as_of`, 4C1 uses the inherited snapshots in day and acceptance order
(Planner D5). The final snapshot for the requested day gives its ranges,
severity and open lifetimes. For a day without a request, the most recent
prior snapshot applies, with flags and risk evaluated on the requested day.
Once a flag is received, a historical exposure counts as exploited from
`exploited_day` inclusive. The read applies this date to the historical
advisory revision and leaves stored snapshots and replay records intact.

State snapshots and caller-scoped replay records survive restart and Stage 4
export/import. Cached responses remain byte-for-byte unchanged, including
legacy Stage 3 responses without the new fields (Planner D3). Legacy imported
records and snapshots may omit optional days; present days must be null or
integers between publication and the containing state's highest day.

Amendments enforce the explicit 1–10 range bound now. The inherited publication
handler and legacy import remain unchanged; publication-bound remediation is
reserved to 4E2 (Planner D4). Risk acceptance reads are described below.

Run the 4C1 checks from the repository root.

```sh
cd stage-4
python3 -m unittest tests.test_s4_c1_deadlines_history -q
python3 -m unittest tests.test_s4_b1_advisories tests.test_s4_b2_advisory_mutations -q
python3 -m unittest discover -s tests -q
```

## 4C2a durable moments and legacy imports

New Stage 4 state files and `/_test/export` documents use top-level
`"format": 2`, even when no advisories or successful requests exist. The
baseline is the reset or imported state image and the count of inherited
snapshots. Each successful timed mutation appends a compact moment containing
its request `day`, zero-based acceptance `position`, and `replay_key`. The
referenced idempotency entry holds its path, normalized inputs and cached
response. Effective order is `(day, position)`; the moment list itself is in
acceptance order. Snapshots still serve `as_of`.

Recognized pre-marker (`"format": 1`) imports start with no moments and set
both `scan_floor` and `known_floor` to the imported highest accepted day.
This includes frozen Stage 3 exports and pre-marker Stage 4 exports. Their
usable snapshots and cached response bytes are retained. The separate
`history_floor` still bounds `as_of`; an import without usable snapshots at a
positive day starts its readable history at that day. Native resets start
with zero floors, and format 2 import preserves the stored floors and moments.
A native import validates each moment's canonical caller and retry key and
its normalized timed request. Each post-baseline snapshot must correspond to
one moment in effective order `(day, position)`, preserving snapshot order
within a day. Its new successful replay records must match that effective
prefix, including the original cached status and body bytes. Request values
must match by JSON type at every level, but object key order does not matter.
Inherited replay records keep their original inputs and response bytes.
Malformed imports return `422 validation_failed` before replacing live or
on-disk state.

Replays, refusals, reuse conflicts and invalid requests do not add moments
or advance the accepted day. Durable refusals still replay their original
status and body.

Run from `stage-4`:

```sh
python3 -m unittest tests.test_s4_c2a_moments -q
python3 -m unittest tests.test_s1e_state_transfer tests.test_s3_3b1_history \
  tests.test_s3_3b3_asof_history tests.test_s3_3b5_deployment_asof \
  tests.test_s3_3c1_import tests.test_s3_3c2_roundtrip \
  tests.test_s4_b1_advisories tests.test_s4_c1_deadlines_history -q
python3 -m unittest discover -s tests -q
```

## 4C2b2 late scans

A fresh `POST /deployments/{id}/scans` may report a day up to 14 days
before the fleet's highest accepted day, inclusive. The earliest accepted
scan day is `max(highest_day - 14, scan_floor)`. A fresh scan before that
boundary returns `409 stale_time`; all other timed mutations still reject
 a day below the highest accepted day. The order is token, permission,
deployment lookup, key/body validation, replay or key reuse check, stale
time, then release eligibility. Exact retries return their cached status
and body even after their day is outside the window or below the import
floor.

A scan can install only releases available at its effective moment, after
previously accepted same-day requests (Planner D7). A later release is
`409 unknown_release` even if it is in the current catalog. Ecosystem version
equivalence still applies, and a yank does not bar the installed version.
A first stale or unknown-release response can be cached without changing
the accepted day, domain state or snapshot history.

A late report changes the deployment and its open exposure lifetimes from
its effective position until superseded. An empty scan can close an exposure
and a following matching scan reopens it with a new `opened_day`. Current
and `as_of` views reflect the resulting scan and advisory order; the fleet
day never goes backwards. Scan POST returns the current deployment (Planner
D8): its packages and `last_scan_day` still come from the latest effective
scan, even if that scan supersedes the new report. Existing plans and cached
responses retain their original bytes; a new plan uses the recomputed current
exposures.

## 4E1 quarter transfer verification

Use distinct temporary `STATE_PATH`s and ports for each service. Launch
`python3 -m exposure_service` from the directory of the stage you want to run.
Transfer the source's `GET /_test/export` body as-is to the recipient's
`POST /_test/import` (expect `204`); stop and relaunch the recipient against
its same state path to check persistence. For example, with services already
running, `SOURCE` and `TARGET` set to their localhost base URLs, and `WORK`
set to a private temporary directory:

```sh
curl -fsS "$SOURCE/_test/export" -o "$WORK/quarter.json" &&
  curl -fsS -o /dev/null -w '%{http_code}\n' \
    -H 'Content-Type: application/json' --data-binary "@$WORK/quarter.json" \
    "$TARGET/_test/import"
```

Import replaces the recipient state and carries its source credentials and
saved replies. Use the test routes only in a local test environment; remove
the temporary exports and state files after verification, and do not commit
them.

To reproduce the combined transfer check, run this from `stage-4/` in the
full checkout (the test launches the unchanged sibling Stage 2 and Stage 3
services and cleans up its own stores):

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest tests.test_s4_e1_transfer -q
```

The test imports a real Stage 2 quarter into Stage 3, advances it, then
imports that export into Stage 4. It checks the inherited `as_of` floor
separately from the Stage 3 cutoff for scans and `known`, and retries the
original requests against the original status and body bytes. The migrated
quarter is extended with native mutations, reopened, then transferred as
format 2 into an independent store. Both stores must preserve the complete
image and produce the same results for fresh late-scan and planning
requests; an inconsistent interval must leave the recipient unchanged.

## Inherited Stage 3 operating guide

The Stage 3 runtime is self-contained in `exposure_service/` and uses only the
Python 3.12 standard library. No package installation or network fetch is
needed. Run the following commands from the repository root unless stated
otherwise.

## Direct launch

```sh
cd stage-4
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
context is `stage-4`, and the recipe copies only `exposure_service/`, not tests,
repository state, fixtures, or logs. It performs no installs or network fetches.
Use a clean checkout for the build context: `COPY` includes any local files
inside `exposure_service/`, such as Python bytecode caches from direct runs.

```sh
docker image inspect python:3.12-slim >/dev/null
docker build --pull=false --network=none -t exposure-service:stage4 stage-4
docker volume create exposure-stage4-state
docker run -d --name exposure-stage4 -p 8080:8080 \
  -e PORT=8080 -e STATE_PATH=/var/lib/exposure/state.json \
  -v exposure-stage4-state:/var/lib/exposure exposure-service:stage4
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
docker stop exposure-stage4
docker rm exposure-stage4
docker run -d --name exposure-stage4 -p 18080:9090 \
  -e PORT=9090 -e STATE_PATH=/var/lib/exposure/state.json \
  -v exposure-stage4-state:/var/lib/exposure exposure-service:stage4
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

From the repository root, this launches the documented module from `stage-4/`
on a free non-default port with a temporary state path, checks both public
endpoints, stops the process, and removes its temporary directory. It uses no
third-party packages. This checks the runbook launch contract only; it does not
exercise persistence across SIGKILL or satisfy criterion 28.

```sh
cd stage-4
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

with tempfile.TemporaryDirectory(prefix=".s4-e2c-", dir=Path.cwd()) as tmp:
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

Run the complete Stage 4 suite from the repository root:

```sh
cd stage-4 && python3 -m unittest discover -s tests -q
```

Keep the sibling `stage-1/`, `stage-2/` and `stage-3/` checkouts in the
repository layout for carried compatibility coverage. In particular,
`tests/test_s4_e1_transfer.py` launches the unchanged sibling Stage 2 and Stage
3 services to obtain genuine exports; an isolated copy of `stage-4/` is
sufficient for the runtime/image, but not for this complete checkout-based test
workflow. The suite can exceed two minutes. This delivery documentation update
makes no new full-suite claim; criterion 23's live exercise remains a separate
delivery gate.
