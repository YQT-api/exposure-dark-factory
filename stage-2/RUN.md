# Stage 1 exposure service

This directory contains the complete offline Stage 1 service. It uses only the
Python 3.12 standard library; no package installation or network access is
required.

## Launch

Direct launch (the same module command used by the image):

```sh
cd stage-1
PORT=8080 STATE_PATH="$PWD/state.json" python3 -m exposure_service
```

`PORT` defaults to `8080`, and the server binds `0.0.0.0`. `STATE_PATH` defaults
to `state.json` in the working directory. Its parent directory is created at
startup. The state file is durable and is atomically replaced after every
accepted mutation; the replacement is flushed before the response is sent.
Keep the path on a writable persistent volume. One process should own a state
file; multi-process sharing is unsupported. Invalid state prevents startup.

Health readiness is public and returns JSON status 200:

```sh
curl -fsS "http://127.0.0.1:${PORT:-8080}/health"
```

## Docker

The image build is offline after the base image is already present locally. The
Dockerfile copies only `exposure_service/`; it does not run pip or download
anything. It runs as non-root user `exposure`, exposes 8080, and declares
`/var/lib/exposure` as a writable volume. `STATE_PATH` defaults to
`/var/lib/exposure/state.json` and `PORT` is honored:

```sh
cd stage-1
docker build --pull=false -t exposure-service:stage1 .
docker run --rm -p 8080:8080 -e PORT=8080 \
  -e STATE_PATH=/var/lib/exposure/state.json \
  -v exposure-state:/var/lib/exposure exposure-service:stage1
curl -fsS http://127.0.0.1:8080/health
```

Docker was not used for this handoff because availability is environment
specific; the direct module launch below is the verification evidence.

## Verification

Run the complete suite from `stage-1`:

```sh
PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD" python3 -m unittest discover -v
```

The Stage 1 verification run completed successfully: 42 tests, 23.198
seconds, exit code 0 (`OK`). Also run:

```sh
git diff --check
```

The direct persistence check uses the module command, a temporary
`STATE_PATH`, and proves health readiness, reset, an authenticated release
mutation, SIGKILL, restart on the same path, and durable idempotent replay:

```sh
state="$PWD/s1f-state.json"; rm -f "$state"
PORT=18765 STATE_PATH="$state" python3 -m exposure_service & pid=$!
# poll GET /health; POST /_test/reset with a valid config; POST /releases
# with Authorization: Bearer feed and Idempotency-Key: persist
kill -9 "$pid"
PORT=18765 STATE_PATH="$state" python3 -m exposure_service & pid=$!
# poll GET /health; repeat the identical authenticated POST /releases request
# and verify the original 201 response is replayed
kill "$pid"; rm -f "$state"
```

Actual direct-check output was:

```text
health=200 reset=204 mutation=201
after-kill-restart health=200 replay_status=201 persisted_release=yes
```

## Planner decisions and implementation scope

The service implements the complete `SPEC.md` Stage 1 scope: strict JSON and
shared validation; authentication, stable caller identity, authorization and
permission-before-path/body precedence; stale accepted time; durable,
caller-scoped idempotency including parsed-JSON equality, byte/status replay,
and durable refusals; releases, advisories, exploitation, scans, token
rotation, deployments and changes; exposure lifecycle, continuity, fix-by and
summary; deterministic planning and scoring; exposure pagination; export and
validated import; and atomic persistence.

The recorded planner decisions are:

- `/health` is public. Unknown routes and methods require authentication except
  `/health` and `/_test/*`; then return 404. Known routes preserve permission
  before path/body validation. Other-team deployments are hidden with 404.
- Exposure query parameters are only `deployment_id`, `limit`, and `after`;
  unknown or repeated parameters are 422. Cursors are exclusive lexical
  deployment/advisory pairs and need not identify an existing exposure.
- An advisory's affected range remains one continuous exposure across installed
  version changes; close and reopen creates new dates.
- Idempotency bodies compare as parsed JSON values (object key order ignored),
  while original bytes and status are replayed. Validated refusals persist and
  do not advance the accepted day.
- Plan upgrades are ordered by deployment ID then package. Candidate scoring
  considers all newer released targets, all advisories, windows, criticality,
  severity, likelihood, exploitation, deadlines, future slots, removed versus
  introduced exposure value, and deterministic numeric-version/ID tie breaks.
  Plans fill available slots, rank deterministically, and do not mutate fleet
  state or exposure lifetimes.
- Reset validates the complete candidate before writing, clears all domain
  collections, token history and retries, and sets accepted day to zero while
  retaining current token history. Import validates the entire exported state
  before publication.
- Persistence writes and fsyncs a temporary sibling, atomically replaces the
  target, then fsyncs its directory. Publication and failure behavior preserve
  the committed state.

No generated state or temporary files are part of the deliverable.
