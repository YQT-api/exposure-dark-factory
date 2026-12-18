# Stage 3 Substage 1 — baseline copy handoff

The `stage-3/` baseline is a verbatim copy of `stage-2/`, with the repository
`SPEC-3.md` added. No Stage 3 implementation or tests were changed.

## Verification

The copied trees were independently compared with:

```sh
diff -qr stage-2 stage-3 --exclude=HANDOFF-S3-BASELINE-BUILDER.md --exclude=SPEC-3.md
```

The command produced no output (exit status 0). The added specification was
checked with:

```sh
cmp SPEC-3.md stage-3/SPEC-3.md
```

The command produced no output (exit status 0).

The complete baseline copy is committed as the single commit for this
substage. Frozen-stage preservation
was checked with:

```sh
git diff HEAD^ -- stage-1 stage-2
```

Checker should independently repeat the tree comparison and frozen-stage check
before any Stage 3 extension.

## Commit

The complete baseline copy commit is `a29ad3692b3655179e4adbb2e53117ec459d0cda`.
