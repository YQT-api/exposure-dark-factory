# S3-3D3A Builder handoff — criterion 26

Dispatch: `a30fe30`, following D2 at `a67824d`. Runbook implementation: `9a821df`. The only implementation change is `stage-3/RUN.md`; `stage-3/Dockerfile` is unchanged. This note is a separate commit. Independent Checker review requested; criteria 27 and 28 remain pending.

## Gate 1 — static image recipe inspection

From the repository root, inspected with `cat stage-3/Dockerfile stage-3/exposure_service/__main__.py` and `sed -n '168,188p' stage-3/exposure_service/store.py`:

- `FROM python:3.12-slim`; the only `RUN` creates `exposure` (UID 10001) and creates/chowns `/var/lib/exposure`. No package install, downloader or network fetch occurs in the recipe. A clean `stage-3` context and a preloaded base suffice; the only `COPY` is `exposure_service` into `/srv/exposure`, not state, tests, fixtures or logs.
- `USER exposure` precedes `CMD ["python3", "-m", "exposure_service"]`. The default state file `/var/lib/exposure/state.json` is inside the owned directory and declared volume. `Store` creates the state parent and uses a temporary sibling for atomic replacement.
- The image sets `PORT=8080`; `EXPOSE 8080` is metadata. `__main__` reads both `PORT` and `STATE_PATH` from the environment, with direct fallbacks `8080` and `state.json`, and binds `0.0.0.0`.

Confirmed tracked runtime imports and runbook link targets from the root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import ast, pathlib, re, shutil, subprocess, sys
p = pathlib.Path('stage-3')
files = subprocess.check_output(['git', 'ls-files', 'stage-3/exposure_service'], text=True).splitlines()
assert files and all(pathlib.Path(f).suffix == '.py' for f in files)
modules = set()
for f in files:
    for node in ast.walk(ast.parse(pathlib.Path(f).read_text())):
        if isinstance(node, ast.Import):
            modules.update(a.name.split('.')[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules.add(node.module.split('.')[0])
assert modules <= sys.stdlib_module_names
links = re.findall(r'\]\(([^)]+)\)', (p / 'RUN.md').read_text())
for link in links:
    target = (p / link.split('#')[0]).resolve().relative_to(pathlib.Path.cwd())
    subprocess.run(['git', 'ls-files', '--error-unmatch', str(target)], check=True, stdout=subprocess.DEVNULL)
assert shutil.which('docker') is None
print(f'{len(files)} tracked service sources, imports stdlib-only; {len(links)} tracked runbook link targets; Docker unavailable.')
PY
python3 --version
```

Exit 0; output:

```text
11 tracked service sources, imports stdlib-only; 12 tracked runbook link targets; Docker unavailable.
Python 3.12.3
```

Earlier draft checks found existing `__pycache__` files in the local service directory, made a brittle `RUN`-continuation match, and found two broken inherited-spec links. The runbook now explicitly requires a clean build context, both links point to the root specifications, and the final recipe inspection used the literal Dockerfile and entry point. No unrelated files or local caches were removed. `command -v docker` also found no binary. **No image build or container run was performed.**

## Gate 2 — Stage 3 runbook

Replaced Stage 1 instructions and stale results with root-relative direct and Docker commands (`--pull=false --network=none`), the cached-base prerequisite, public URLs, default and custom port/path behavior, reusable named state volume, bind-mount and custom-path permissions, one process per state file, and the Stage 3 discovery command with sibling checkout requirements. Linked the requires/via, history/import and planning decisions, including the bounded-miss limitation. No new full-suite result is claimed.

## Gate 3 — direct launch only, with cleanup

Executed the exact smoke-check block in `RUN.md` from the repo root:

```sh
awk '/^## Direct launch sanity check/{section=1} section && /^```sh$/{body=1; next} body && /^```$/{exit} body' stage-3/RUN.md | sh
```

Exit 0; output:

```text
launch: PORT=39193 STATE_PATH=/home/hatch/workspace/dark-factory/stage-3/.s3-d3a-272gys95/state.json python3 -m exposure_service
health=200 body={"status":"ok"}
dashboard=200 content_type=text/html; charset=utf-8 html=yes
process_stopped=yes returncode=-15
temporary_directory_removed=True
```

`-15` is the deliberate SIGTERM on cleanup. `find stage-3 -maxdepth 1 -name '.s3-d3a-*' -print` emitted no paths. The two public GETs were unauthenticated; they verify startup and responses, not a state write, crash recovery, image launch, or the criterion-28 exercise. The discovery suite was not run for D3A.

## Whitespace and scope

From the root, `git diff --check`, `git diff --cached --check`, and `git diff --check a30fe30..HEAD` exited 0 with no output. `git diff --exit-code a30fe30 -- stage-3/Dockerfile` exited 0 with no output. For the implementation commit, `git diff --name-status a30fe30..9a821df` listed only `M stage-3/RUN.md`. After committing this note, the same dispatch-range scope check lists only `M stage-3/RUN.md` and `A stage-3/HANDOFF-S3-3D3A-BUILDER.md`. `git status --short` is not globally empty: the pre-existing unrelated modified/untracked files remain untouched and uncommitted by D3A.
