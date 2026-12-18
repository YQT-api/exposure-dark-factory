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
`409 unknown_release` even if it is in the current catalog. Ecosystem
version equivalence still applies, and a yank does not bar the installed
version. A first stale or unknown-release response can be cached without
changing the accepted day, domain state or snapshot history.

A late report changes the deployment and its open exposure lifetimes from
its effective position until superseded. An empty scan can close an
exposure and a following matching scan reopens it with a new `opened_day`.
Current and `as_of` views reflect the resulting scan and advisory order;
the fleet day never goes backwards. Scan POST returns the current
deployment (Planner D8): its packages and `last_scan_day` still come from
the latest effective scan, even if that scan supersedes the new report.
Existing plans and cached responses retain their original bytes; a new
plan uses the recomputed current exposures.

The service publishes the live state, scan response, acceptance moment and
updated snapshots together. Native snapshots follow effective day and
same-day acceptance order. Each has the applicable successful replay
prefix. The inserted snapshot inherits replay entries from its predecessor
(or the baseline); existing snapshots retain their original refusals
(Planner D9). The legacy baseline and inherited snapshots are unchanged.
Format 2 export/import and restart preserve the result.

Run from `stage-4`:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest tests.test_s4_c2b2_late_scans -q
python3 -m unittest discover -s tests -q
```

## 4C3 reading what was known

`GET /exposures` and `GET /summary` accept `known` only with `as_of`, for
example `/summary?as_of=4&known=6`. Each is a single nonnegative decimal
day; leading zeros are allowed. The service checks `limit` and `after`
on exposures first, then `as_of` (including `history_floor`), then `known`.
Missing `as_of` or invalid `known` returns `422 validation_failed`.
The bounds are inclusive: `max(as_of, known_floor) <= known <= highest_day`.
The `known_floor` is the highest day of a legacy import (zero after reset),
independent of the earlier history that may still be readable with `as_of`.

The service stops before the first successful request accepted with a
request day above `known`. Later arrivals are excluded even if they report
an earlier day. Refusals and retries do not move that cutoff. The retained
requests apply by day and then acceptance order within a day, with scan and
exposure history reconstructed before filtering and paging. Deadlines,
flags and risk are evaluated at `as_of`; a backdated exploit flag counts
only if it was learned within the prefix or inherited from a legacy import.
Authentication uses current credentials. Reads make no changes to state,
and restart and format 2 transfer preserve both floors and results.

Run from `stage-4`:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest tests.test_s4_c3_known_reads -q
python3 -m unittest discover -s tests -q
```

## 4D1 risk acceptance and reads

A team can accept an open exposure on one of its deployments; ops can
accept an open exposure on any deployment. Send `POST /acceptances` with
an `Idempotency-Key` of 1–200 characters and exactly this body shape:

```json
{"deployment_id":"d1","advisory_id":"A1","until":40,"day":12}
```

Both IDs use the inherited identifier syntax. `day` and `until` are
nonnegative integers, and `until` must be at least `day`. Success is
`201 {"acceptance":{"deployment_id":"d1","advisory_id":"A1","from":12,"until":40}}`.
The highest accepted day can advance to `day`, not `until`.

Like freezes (Planner D2), the service checks token, permission, key
and body validation, replay or key reuse, stale time, deployment ownership
or existence, then exposure eligibility. Feed and scanner get `403` before
validation. Invalid bodies return `422 validation_failed` even when the
deployment is missing. A valid fresh-key stale request returns
`409 stale_time` before a deployment `404 not_found` (also used for another
team's deployment). A visible deployment without an open exposure to the
advisory, including an unknown advisory, returns `409 not_exposed`. For a
valid body, the same caller identity, key, path and body replay the original
status and bytes, even after a token rotation or a change in eligibility.
Changing a valid body or path with a used key returns
`409 idempotency_key_reuse`. First stale-time or required-state refusals only
save the replay record; retries, validation errors and reuse do not write.

Intervals accumulate per deployment/advisory pair. Each exposure row has
`accepted_until`: the largest `until` of an interval covering the selected
day (both ends inclusive), or `null`. Current reads use the highest accepted
day; `as_of` reads use that day, within the `known` prefix when supplied.
An interval follows the pair across closures and reopenings (D10), even if a
late scan removes the exposure from the acceptance's original effective day.
It does not move `fix_by` or change the installed version, `via`, or exploitation
flag. Covered exposures still count as open and, when exploited, as exploited
open, but add no risk or overdue count. The dashboard keeps its existing
state labels: `exploited` for an exploited accepted row and `open` otherwise.
Risk and overdue status follow the usual rules again after coverage expires.

Format 2 saves the intervals with the live state and relevant snapshots.
Earlier images without the field mean no intervals (D11). Restart and import
retain the three read/scan floors, inherited history, and cached response
bytes. The importer checks interval and native moment consistency without
rechecking exposure eligibility against revised scan history.

Run from `stage-4`:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest tests.test_s4_d1_acceptances -q
python3 -m unittest discover -s tests -q
```

## 4D2 accepted-risk plans and failed upgrades

Plans use the requested `day`, not the prior highest accepted day, and
match acceptances by deployment and advisory. Under Planner D12
(human-overridable), an open pair covered on the plan day is excluded
from closure gains, tie-break counts, ordinary retries and joint search
objectives for that entire plan, even if its interval ends during the
lookahead. A plan may leave slots unused when only accepted exposures
could be fixed. Acceptance is not a freeze: a valid upgrade can close
an accepted pair incidentally or be a dependency helper for an uncovered
pair. Normal requirement checks and shared-slot accounting still apply.

An exposure left open is not newly exposed. If a target would open a
pair not currently exposed, including re-entry into a range, it is
scored as opening on the plan day. Its penalty is zero on covered days
and uses normal daily weight after coverage expires. Both interval ends
are inclusive: `[0,0]` can suppress a fix on day 0, but not on day 1
if the exposure remains open and the deployment is eligible.

A plan is advice, not a scan. If a team does not carry out an upgrade,
its installed packages, last scan and open exposure lifetimes are
unchanged. A later eligible day's plan can propose the same fix again;
a scan reporting the fixed version closes the exposure. One plan per
day still applies. Exact idempotent retries return the originally stored
status and bytes, even after time, coverage or installed versions change.

Run from `stage-4`:

```sh
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest tests.test_s4_d2_accepted_planning -q
python3 -m unittest discover -s tests -q
```

## Inherited Stage 3 operating guide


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
