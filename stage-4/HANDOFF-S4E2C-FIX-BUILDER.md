# 4E2c criterion 21 checkpoint correction

Updated `stage-4/RUN.md` so its delivery instructions consistently target Stage 4:
Docker build context and image tag, named container and volume, restart commands,
direct launch directory and temporary-directory prefix, and the full-suite command.
The inherited Stage 3 operating guide remains as compatibility context.

## Verification

Ran from the repository root:

```sh
python3 - <<'PY'
from pathlib import Path

text = Path("stage-4/RUN.md").read_text()
required = [
    "docker build --pull=false --network=none -t exposure-service:stage4 stage-4",
    "docker volume create exposure-stage4-state",
    "docker run -d --name exposure-stage4",
    "-v exposure-stage4-state:/var/lib/exposure exposure-service:stage4",
    "docker stop exposure-stage4",
    "docker rm exposure-stage4",
    "cd stage-4 && python3 -m unittest discover -s tests -q",
]
for value in required:
    assert value in text, f"missing Stage 4 delivery instruction: {value}"
for value in ("exposure-service:stage3", "exposure-stage3", "--name exposure-stage3"):
    assert value not in text, f"stale Stage 3 delivery instruction: {value}"

launch = text.split("## Direct launch sanity check", 1)[1].split("## Tests and delivery status", 1)[0]
assert "cd stage-4" in launch
assert 'prefix=".s4-e2c-"' in launch
print("criterion 21 static contract: OK")
PY

git diff --check -- stage-4/RUN.md stage-4/HANDOFF-S4E2C-FIX-BUILDER.md
```

Result: `criterion 21 static contract: OK`, exit 0; `git diff --check` exited 0
with no output. No Docker build, container run, or unittest suite was performed.

## Checker handoff

The checker should rerun the static contract against the committed candidate blob,
not only the worktree copy. Criteria 1-20 and 22-23 remain covered by the prior
committed reviews; this checkpoint addresses criterion 21 only.
