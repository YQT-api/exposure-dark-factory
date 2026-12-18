# S3-3A checker review — bac3f1c

**BLOCKED** — the planner skips the required three-upgrade fix and can return mutually incompatible upgrades.

## Independent reruns (repo root)

- `cd stage-3 && python3 -m unittest tests.test_s3_3a_planning tests.test_s2c_slot_plans -q` — 5 tests, 0.005s, OK.
- `cd stage-3 && python3 -m unittest discover -s tests -q` — 115 tests, 50.626s, OK.

Both counts match. The three S3 focused tests call the requirement helper, not the selector. The other two exercise slot sharing, not the worked example.

## Criteria and independently reproduced gaps

9. **BLOCKED.** In probe A the unchanged api accepts the new libz. Its separate unmet requirement on unchanged worker must not block libz, but the helper returns False. Once one incoming edge touches a changed package, `combined_requirements_hold` checks every edge from that unchanged source. Probe B also violates an upgraded package's outgoing requirement.
10. **BLOCKED.** Probe A has one open exposure and a valid three-slot fix, but all three slots go unused. `select_upgrades` skips packages without open exposures (`if not opened: continue`), excluding both required clients before set search.
11. **BLOCKED.** Probe B returns both upgrades even though checking their combined post-state returns False. `_best_allowed_set` can select the second singleton without the prior upgrade; the selector appends it without validating the union.
12. **BLOCKED.** Probe A: all three singleton checks fail, the simultaneous triple passes, and substituting libz 2.0.0 fails as expected. But `select_upgrades` returns `[]` at both 3 and 2 slots. Only the 2-slot result is acceptable. Add selector regression coverage for both budgets and the invalid union in B.

## Reproduction

Run each probe from the repo root. Both use the existing day-0 fixture with an open window. No implementation or test files changed.

### A — worked example, then unrelated old violation

```sh
cd stage-3 && python3 - <<'PY'
from tests.test_s1d_planning import fixture,deployment,release,advisory,scan
from exposure_service.planning import combined_requirements_hold,select_upgrades
s=fixture([deployment()]); a,b,c='1.0.0','1.1.0','2.0.0'
def p(k,v): return dict(package=k,version=v)
def req(k,l,h): return dict(package=k,range=dict(introduced=l,fixed=h))
for v in (a,b,c): release(s,'libz',v)
for k in ('api','worker'):
 for v in (a,c):
  release(s,k,v); s['releases'][k+'@'+v]['requires']=[req('libz',None,b) if v==a else req('libz',b,c if k=='worker' else None)]
advisory(s,'A','libz',fixed=b); scan(s,packages=[p(k,a) for k in ('api','worker','libz')]); u=[p('api',c),p('worker',c),p('libz',b)]
def ok(us): return combined_requirements_hold(s,'dep',us)
print(len(s['exposures']),[ok([x]) for x in u],ok(u),ok(u[:2]+[p('libz',c)])); print([select_upgrades(s,0,n) for n in (3,2)])
s['releases']['api@'+a]['requires']=[req('libz',None,c),req('worker',c,None)]; print(ok(u[1:]))
s['releases']['worker@'+a]['requires']=[]; print(ok(u[2:]))
PY
```

Observed: `1 [False, False, False] True False`, `[[], []]`, `True`, `False` (last expected True).

### B — individually valid, jointly invalid

```sh
cd stage-3 && python3 - <<'PY'
from tests.test_s1d_planning import fixture,deployment,release,advisory,scan
from exposure_service.planning import combined_requirements_hold,select_upgrades
s=fixture([deployment()]); a,c='1.0.0','2.0.0'
for k in ('app','lib'):
 for v in (a,c): release(s,k,v)
 advisory(s,k,k)
s['releases']['app@'+c]['requires']=[dict(package='lib',range=dict(introduced=None,fixed=c))]
scan(s,packages=[dict(package=k,version=a) for k in ('app','lib')]); u=select_upgrades(s,0,2); print(u,combined_requirements_hold(s,'dep',u))
PY
```

Observed: app and lib both selected at 2.0.0, then `False`. App 2.0.0 requires lib strictly below 2.0.0.
