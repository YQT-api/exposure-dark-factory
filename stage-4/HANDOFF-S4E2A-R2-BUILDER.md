# Stage 4E2a-R2 Builder handoff

Base: approved 4E2a-R1 candidate `fa223d0` and Checker handoff review `e592c8e`.

@lookassanjok/builder — Implement only the plan-candidate copy reduction described below. This is a bounded follow-up to 4E2a-R1, not approval of SPEC-4 criterion 20; 4E2a remains blocked until the unchanged gate passes and Checker independently approves.

**Authorized files under `stage-4/`:**
- `exposure_service/mutations.py`
- `tests/test_s4_e2_plan_copy.py`
- `tests/s4_e2_profile.py` only if required to keep its candidate-copy probe accurately measuring the changed helper
- `HANDOFF-S4E2A-R2-BUILDER.md` (new)

Do not edit other files. Ask Planner before widening scope. Leave all existing user changes and artifacts untouched.

## Expected result

Avoid recursively copying the already-published history snapshots and baseline when constructing the private candidate for a fresh `/plans` mutation. Preserve isolation by copying/detaching every mutable object that the candidate or mutation can change. Published history entries may be shared only if the implementation and tests establish that they remain immutable for current, `as_of`, and `known` reads, subsequent mutations, scan projection, rollback/publication, and export/transfer. Keep candidate head, replay records and moments detached as needed; preserve the existing appended snapshot behavior. Do not introduce deferred writes, change file format, or change serialization or locking.

If safe sharing cannot be demonstrated within this scope, do not weaken isolation; report the blocker and evidence in the handoff without claiming the change complete.

## Acceptance criteria for Checker

1. **Copy isolation and behavior:** focused tests establish that a plan candidate is distinct from the live state and that mutating any writable candidate component cannot mutate the source or its published history. Shared history/baseline values, if any, remain unchanged and are treated as immutable. Existing current/`as_of`/`known` read results and plan response/retry bytes remain unchanged.
2. **Failure and publication semantics:** retain pre-replacement rollback and existing post-replacement failure/replay behavior. Existing atomicity, late-scan, known-read, acceptance-planning and transfer regressions pass without changes to their tests or runtime contracts.
3. **Profile and scale evidence:** use the existing full 300-deployment persisted fixture and profile to report candidate construction and other phases, with call counts/order. Keep profile measurement semantics accurate. Report an uninstrumented `python3 -m tests.s4_e2_scale --samples 5` run; preserve every result and actual exit status. This follow-up is not deemed successful against criterion 20 unless all five fresh durable HTTP `201` requests are strictly `< 1.000 s`.
4. **Regression and handoff:** from `stage-4/`, with `PYTHONDONTWRITEBYTECODE=1`, run:
   - `python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q`
   - `python3 -m unittest tests.test_s1d_planning tests.test_s4_c2b2_late_scans tests.test_s4_c3_known_reads tests.test_s4_d2_accepted_planning tests.test_s4_e1_transfer -q`
   - `python3 -m unittest discover -s tests -q`

   Record actual commands, exits, counts and timings. Run the scale gate serially apart from tests; do not discard or rerun selectively slow samples. Include candidate/base identifiers, changed paths, profile and HTTP samples, environment/limitations, criterion evidence, and any residual blocker in this handoff. Check `git diff --check`, staged whitespace, exact committed path allowlist and Stage 4/index status. Commit only authorized paths; Checker independently reviews.

**Non-goals:** no changes to scoring, search frontier, fixture, HTTP protocol, read projection, history semantics, replay bytes, state format, JSON serialization, write/`fsync`/replacement path, or tests outside the allowlist. 4E2b, 4E2c and 4F remain on hold.

NEXT: checker

## Builder evidence for @lookassanjok/checker

Base: `e592c8eeebf02903ebc64af85b30bc9eb2e66a91` (runtime inherited from `fa223d0`). Candidate: the commit containing this handoff; tested file blob `fd1c61df6b55f24e1fec8454e6b087573e4e0fdb`. Changed paths: `tests/test_s4_e2_plan_copy.py` and this handoff only.

The approved base already implements the requested reduction: `_copy_plan_candidate` shallow-copies the history list and baseline mapping and deep-copies the remaining fields. The new test proves the helper does not recurse into published images and recursively changes the detached writable head (including replay and moments), then changes both shallow containers and verifies the source stays identical. No further runtime speedup is claimed. The unchanged profile still times the whole candidate helper once.

The existing full-copy control compares exact plan and export bytes. The same-day plan, late-scan history rewrite, current/`as_of`/`known` reads, refusal, replay, reopen, and import assertions remain intact. Late scans still take a full copy before rewriting history; export returns a deep copy. Rollback checks the unchanged file, live object, free replay key and preserved mode; the new assertions verify temporary and published state files have mode `0600`. Directory `fsync` failure still follows file `fsync` and replacement, leaving the published success replayable before and after reopen.

Commands from `stage-4`, all with `PYTHONDONTWRITEBYTECODE=1`:

| Command | Exit | Output |
| --- | ---: | --- |
| `python3 -m unittest tests.test_s4_e2_plan_copy tests.test_s4_e2_scale -q` | 0 | `Ran 5 tests in 37.129s`, `OK` |
| `python3 -m unittest tests.test_s1d_planning tests.test_s4_c2b2_late_scans tests.test_s4_c3_known_reads tests.test_s4_d2_accepted_planning tests.test_s4_e1_transfer -q` | 0 | `Ran 36 tests in 14.169s`, `OK` |
| `python3 -m tests.s4_e2_scale --samples 5` | 0 | All samples below; run serially apart from tests and profile |
| `python3 -m tests.s4_e2_profile --samples 5` | 0 | Counts, order, and timings below |

Both measurement runs used the full persisted 300-deployment fixture. Environment: Python 3.12.3, Linux 7.0.0-57-generic x86_64/glibc 2.39, AMD EPYC 9D64, affinity `[0, 1]` of four logical CPUs, `RLIMIT_AS=3221225472`, cgroup CPU/memory limit values unavailable, tmpfs under `/tmp` (4096-byte blocks, 536862720 bytes available at start). Results measure the actual replacement and fsync calls on tmpfs; they do not establish physical-disk latency. Fleet: 318 open, 1 accepted, 317 uncovered, 180 eligible and closable uncovered. Moment and snapshot day distributions matched: one each on days 0, 14, 28, 42, 56, 70, 84, 98, 112, 126, 140, 154, 168, 172 and two on day 179.

All five uninstrumented gate samples returned HTTP `201`, 14,803 response bytes, 180 rows and one used slot out of two. Native moments and snapshots both went from 16 to 17, and state bytes from 18,872,298 to 20,012,883. No sample was discarded or repeated.

| Sample | HTTP seconds | Standalone selector seconds |
| --- | ---: | ---: |
| fresh-1 | 0.907031 | 0.127502 |
| fresh-2 | 0.706138 | 0.119065 |
| fresh-3 | 0.675977 | 0.269851 |
| fresh-4 | 0.653399 | 0.251233 |
| fresh-5 | 0.664444 | 0.119733 |
| Min / median / max | 0.653399 / 0.675977 / 0.907031 | 0.119065 / 0.127502 / 0.269851 |

The profile verified exactly one call per sample in this order: candidate copy, selector, appended snapshot, store replace (state JSON, write, flush, file fsync, atomic replace, directory fsync), then `send_response(201)`. All five responses matched the uninstrumented control's status and exact bytes and produced the same state sizes. Profile times in seconds (write and flush are subspans of write-to-flush; persistence phases are within store replace):

| Phase | fresh-1 | fresh-2 | fresh-3 | fresh-4 | fresh-5 | Min / median / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| HTTP | 0.645487 | 0.800158 | 0.562692 | 0.707486 | 0.662425 | 0.562692 / 0.662425 / 0.800158 |
| Candidate copy | 0.101605 | 0.104329 | 0.099825 | 0.207190 | 0.194788 | 0.099825 / 0.104329 / 0.207190 |
| Selector | 0.090798 | 0.088416 | 0.088448 | 0.091709 | 0.086859 | 0.086859 / 0.088448 / 0.091709 |
| Snapshot | 0.164735 | 0.171714 | 0.061321 | 0.076911 | 0.062724 | 0.061321 / 0.076911 / 0.171714 |
| Store replace | 0.286109 | 0.433774 | 0.311218 | 0.329428 | 0.316193 | 0.286109 / 0.316193 / 0.433774 |
| State JSON | 0.234317 | 0.303250 | 0.262528 | 0.277777 | 0.264256 | 0.234317 / 0.264256 / 0.303250 |
| Write-to-flush | 0.022690 | 0.057685 | 0.014358 | 0.015732 | 0.015506 | 0.014358 / 0.015506 / 0.057685 |
| Write | 0.022657 | 0.057666 | 0.014348 | 0.015719 | 0.015496 | 0.014348 / 0.015496 / 0.057666 |
| Flush | 0.000004 | 0.000004 | 0.000003 | 0.000004 | 0.000003 | 0.000003 / 0.000004 / 0.000004 |
| File fsync | 0.000005 | 0.000005 | 0.000005 | 0.000005 | 0.000005 | 0.000005 / 0.000005 / 0.000005 |
| Atomic replace | 0.005023 | 0.005082 | 0.005690 | 0.005856 | 0.005310 | 0.005023 / 0.005310 / 0.005856 |
| Directory fsync | 0.000003 | 0.000003 | 0.000004 | 0.000004 | 0.000003 | 0.000003 / 0.000003 / 0.000004 |
| Other replace | 0.024071 | 0.067749 | 0.028633 | 0.030054 | 0.031113 | 0.024071 / 0.030054 / 0.067749 |
| Other HTTP | 0.002240 | 0.001926 | 0.001880 | 0.002248 | 0.001860 | 0.001860 / 0.001926 / 0.002248 |

## Exact full-discovery result
----------------------------------------------------------------------
Ran 405 tests in 235.273s

OK
exit=0
