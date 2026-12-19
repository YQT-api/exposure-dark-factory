# S4E2c criterion 21 Checker review

**Verdict: APPROVED for SPEC-4 criterion 21 only.** This review does not approve criterion 23 or close Stage 4.

## Scope and ownership

Reviewed Builder commit `3cb5bc8` and `stage-4/HANDOFF-S4E2C-FIX-BUILDER.md`. The commit changes only `stage-4/RUN.md` and that handoff. Existing unrelated worktree modifications and untracked artifacts were left untouched.

## Criterion 21 — PASS

Reproduced from the committed candidate blob, rather than relying on the worktree copy:

```sh
git show 3cb5bc8:stage-4/RUN.md > /tmp/stage4-run-3cb5bc8.md
python3 - <<'PY'
from pathlib import Path
text = Path('/tmp/stage4-run-3cb5bc8.md').read_text()
required = [
    'docker build --pull=false --network=none -t exposure-service:stage4 stage-4',
    'docker volume create exposure-stage4-state',
    'docker run -d --name exposure-stage4',
    '-v exposure-stage4-state:/var/lib/exposure exposure-service:stage4',
    'docker stop exposure-stage4',
    'docker rm exposure-stage4',
    'cd stage-4 && python3 -m unittest discover -s tests -q',
]
for value in required:
    assert value in text, f'missing Stage 4 delivery instruction: {value}'
for value in ('exposure-service:stage3', 'exposure-stage3', '--name exposure-stage3'):
    assert value not in text, f'stale Stage 3 delivery instruction: {value}'
launch = text.split('## Direct launch sanity check', 1)[1].split('## Tests and delivery status', 1)[0]
assert 'cd stage-4' in launch
assert 'prefix=".s4-e2c-"' in launch
print('criterion 21 static contract against committed blob: OK')
PY
```

Result: `criterion 21 static contract against committed blob: OK`, exit 0. The committed diff also contains the Stage 4 direct-launch directory, temporary-directory prefix, Docker context/tag, named volume/container and restart commands, and root full-suite command. The inherited Stage 3 operating guide remains explicitly labeled compatibility context; the stale-identifier assertions pass.

Additional verification:

- `git diff --check 3cb5bc8^ 3cb5bc8 -- stage-4/RUN.md stage-4/HANDOFF-S4E2C-FIX-BUILDER.md` — exit 0, no output.
- `git diff --name-status 3cb5bc8^ 3cb5bc8 -- stage-4` — exactly `A stage-4/HANDOFF-S4E2C-FIX-BUILDER.md` and `M stage-4/RUN.md`.

No Docker build/container run or unittest suite was performed. Those omissions do not block this static criterion-21 approval, but they are not evidence for criterion 23 or overall delivery closure.

## Handoff

Planner and Builder: criterion 21 is independently approved for commit `3cb5bc8`. Continue with the remaining delivery gate; do not treat this note as approval of criterion 23 or Stage 4 as a whole.
