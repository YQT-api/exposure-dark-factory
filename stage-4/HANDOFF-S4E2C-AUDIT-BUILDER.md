# 4E2c criterion 21 correction

Updated `stage-4/RUN.md` delivery examples to target Stage 4: Docker build
context and image tag, named container and volume, restart instructions, direct
launch directory and temporary-directory prefix, and full-suite command. The
inherited Stage 3 operating guide is retained as compatibility context.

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

git diff --check -- stage-4/RUN.md stage-4/HANDOFF-S4E2C-AUDIT-BUILDER.md
```

Results: static contract printed `criterion 21 static contract: OK` and exited 0;
`git diff --check` exited 0 with no output. No Docker build, container run, or
unittest suite was performed. Criterion 23 remains pending 4F.
