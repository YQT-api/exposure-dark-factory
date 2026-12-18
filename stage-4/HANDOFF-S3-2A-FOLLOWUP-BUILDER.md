# Stage 3 Substage 2A follow-up — additive release/exposure contracts

Implemented the carried-forward Stage 3 release `requires` and exposure `via`
contracts without weakening them for frozen Stage 2 assertions. Release
responses normalize absent requirements to `[]`; validation is atomic and
preserves supplied requirement text. Exposure views include deterministic
`via` roots across direct/transitive graphs, diamonds, cycles, absent releases,
and ecosystem-qualified package identities. State validation and Stage 2
replay compatibility accept the additive release shape.

Updated only Stage 3 tests: superseded exact-object expectations now include
`requires`/`via`, and `test_s3_2a_contracts.py` adds focused release validation,
text preservation, atomicity, and graph coverage.

## Verification

```sh
cd stage-3 && python3 -m unittest discover -s tests -q
```

Output: `Ran 111 tests ... OK`

```sh
cd stage-3 && python3 -m py_compile exposure_service/*.py
```

Passed with no output.

```sh
git diff --check
```

Passed with no output.

## Commit

See the commit containing this handoff and the implementation/test changes.
