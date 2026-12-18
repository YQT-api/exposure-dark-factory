"""Opt-in durable planner timing: python3 -m tests.s3_3d2_audit --samples 5."""
import argparse
from collections import defaultdict
import copy
import http.client
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter

from exposure_service import planning
from exposure_service.exposures import affected, reconcile
from exposure_service.http import Server
from exposure_service.store import Store, initial_state, prepare_state, state_snapshot, validate_state

OLD, FIX, LATER = '1.0.0', '2.0.0', '3.0.0'
ECO = 'wren'
WORKLOADS = ('ordinary', 'stalled', 'mixed')
DAY = 0


def require(pkg, low=FIX):
    return {'package': pkg, 'range': {'introduced': low, 'fixed': None}}


def row(did, pkg, ver=FIX):
    return {'deployment_id': did, 'package': pkg, 'version': ver, 'ecosystem': ECO}


def fixture(name):
    size, width, slots = {'ordinary': (50, 30, 4), 'stalled': (24, 20, 11),
                          'mixed': (24, 20, 4)}[name]
    ids = [f'node-{i:02}' for i in range(size)]
    state = state_snapshot(initial_state({
        'feed_token': 'audit-feed', 'scanner_token': 'audit-scan', 'ops_token': 'audit-ops',
        'teams': [{'team_id': 'platform', 'token': 'audit-team'}],
        'deployments': [{'deployment_id': did, 'team_id': 'platform',
                         'windows': [0, 3], 'criticality': 3 + i % 3}
                        for i, did in enumerate(reversed(ids))],
    }))

    def release(pkg, ver, *requires):
        state['releases'][f'{ECO}/{pkg}@{ver}'] = {
            'package': pkg, 'version': ver, 'ecosystem': ECO,
            'requires': list(requires), 'day': DAY, 'yanked': False,
        }

    def advisory(pkg, severity, fixed=FIX, aid=None):
        aid = aid or pkg
        state['advisories'][aid] = {
            'advisory_id': aid, 'package': pkg, 'ecosystem': ECO,
            'ranges': [{'introduced': OLD, 'fixed': fixed}],
            'severity': severity, 'likelihood': 125, 'published_day': DAY,
            'exploited_day': None,
        }

    packages = ['runtime']
    if name == 'ordinary':
        for i in range(5):
            pkg = f'service-{i:02}'
            packages.append(pkg)
            release(pkg, FIX, require('runtime', OLD))
            advisory(pkg, 95 - i * 5)
        expected = [row(did, pkg) for did in ids for pkg in packages[1:5]]
        unresolved = {'service-04'}
    elif name == 'stalled':
        helpers = [f'plugin-{i:02}' for i in range(10)]
        packages += ['gateway', *helpers]
        for pkg in helpers:
            release(pkg, FIX, require('runtime', FIX if pkg == helpers[-1] else OLD))
        for major in range(2, 6):
            release('gateway', f'{major}.0.0', require(helpers[-1]))
        advisory('gateway', 95)
        expected, unresolved = [], {'gateway'}
    else:
        packages += ['app', 'helper', 'follower', 'blocked']
        release('app', FIX, require('helper'))
        release('helper', FIX, require('app'))
        for ver in (FIX, LATER):
            release('follower', ver, require('app'))
        release('blocked', FIX, require('runtime'))
        advisory('app', 95)
        advisory('follower', 70, aid='follower-early')
        advisory('follower', 50, LATER, aid='follower-late')
        advisory('blocked', 20)
        expected = [row(did, pkg, ver) for did in ids for pkg, ver in
                    [('app', FIX), ('follower', LATER), ('helper', FIX)]]
        unresolved = {'blocked'}

    packages += [f'support-{i:02}' for i in range(width - len(packages))]
    for pkg in packages:
        release(pkg, OLD, *([require('runtime', OLD)] if pkg != 'runtime' else []))
    for did in reversed(ids):
        state['scans'][did] = {'last_scan_day': DAY, 'packages': [
            {'package': pkg, 'version': OLD, 'ecosystem': ECO} for pkg in reversed(packages)]}
    reconcile(state, DAY)
    # Model a valid imported baseline, not a long history of ingestion calls.
    snap = state_snapshot(state)
    state.update(history=[{'day': DAY, 'state': snap}], history_floor=0)
    validate_state(state)
    state = prepare_state(state, importing=True)
    return state, slots, expected, unresolved


def verify(name, state, slots, upgrades, expected, unresolved):
    assert upgrades == expected, name  # Full row dictionaries and order.
    by_deployment = defaultdict(list)
    post = {}
    for upgrade in upgrades:
        did, pkg = upgrade['deployment_id'], upgrade['package']
        by_deployment[did].append(upgrade)
        assert (did, pkg) not in post
        post[did, pkg] = upgrade['version']
    # This fixture is wholly wren: the same target shares a slot fleet-wide.
    paid = {(u['ecosystem'], u['package'], u['version']) for u in upgrades}
    assert len(paid) == {'ordinary': 4, 'stalled': 0, 'mixed': 3}[name] <= slots
    for did in state['scans']:
        assert planning.combined_requirements_hold(state, did, by_deployment[did])
        if name == 'mixed':
            joint = [row(did, 'app'), row(did, 'helper')]
            for single in (*joint, row(did, 'follower'), row(did, 'follower', LATER)):
                assert not planning.combined_requirements_hold(state, did, [single])
            assert planning.combined_requirements_hold(state, did, joint)
    remaining = set()
    for life in state['exposures'].values():
        did, aid = life['deployment_id'], life['advisory_id']
        advisory = state['advisories'][aid]
        if affected(advisory, post.get((did, advisory['package']), OLD)):
            remaining.add((did, aid))
    assert remaining == {(did, aid) for did in state['scans'] for aid in unresolved}


def request_once(path, state, slots, key):
    store = Store(path)
    store.replace(copy.deepcopy(state))
    assert store.state == state and not state['plans'] and not state['idempotency']
    initial_bytes = path.stat().st_size
    body = json.dumps({'day': DAY, 'slots': slots}).encode()
    headers = {'Authorization': 'Bearer ' + state['config']['ops_token'],
               'Idempotency-Key': key, 'Content-Type': 'application/json'}
    with Server(('127.0.0.1', 0), store) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        worker.start()  # Server's constructor has already bound and started listening.
        try:
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=90)
            try:
                start = perf_counter()
                conn.request('POST', '/plans', body, headers)
                response = conn.getresponse()
                data = response.read()
                elapsed = perf_counter() - start
            finally:
                conn.close()
        finally:
            server.shutdown()
            worker.join()
    assert response.status == 201, (response.status, data)
    plan = json.loads(data)['plan']
    assert plan['day'] == DAY and plan['slots'] == slots
    persisted = Store(path).state
    assert persisted['plans'] == {str(DAY): plan}
    assert len(persisted['idempotency']) == 1
    assert len(persisted['history']) == len(state['history']) + 1
    assert persisted['history'][:-1] == state['history']
    assert persisted['history'][-1]['state']['plans'] == persisted['plans']
    return elapsed, plan, (initial_bytes, path.stat().st_size, len(data))


def report(label, samples):
    print(f'  {label} seconds: ' + ', '.join(f'{v:.6f}' for v in samples))
    print(f'  {label} min/median/max: {min(samples):.6f}/{median(samples):.6f}/{max(samples):.6f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=5)
    parser.add_argument('--directory', type=Path, default=Path.cwd(),
                        help='parent directory for disposable durable stores (default: cwd)')
    args = parser.parse_args()
    if args.samples < 5:
        parser.error('at least five samples per workload are required')
    http_times = []
    with TemporaryDirectory(prefix='.d2-audit-', dir=args.directory) as directory:
        for name in WORKLOADS:
            state, slots, expected, unresolved = fixture(name)
            before = copy.deepcopy(state)
            selector, http = [], []
            first_plan = None
            for i in range(args.samples):
                start = perf_counter()
                upgrades = planning.select_upgrades(state, DAY, slots)
                selector.append(perf_counter() - start)
                verify(name, state, slots, upgrades, expected, unresolved)
                assert state == before
                elapsed, plan, sizes = request_once(Path(directory) / f'{name}-{i}.json',
                                                    state, slots, f'd2-{name}-{i:04}')
                http.append(elapsed)
                verify(name, state, slots, plan['upgrades'], upgrades, unresolved)
                if first_plan is None:
                    first_plan = plan
                assert plan == first_plan
            http_times.extend(http)
            print(f'{name}: deployments={len(state["scans"])} installed_total='
                  f'{sum(len(s["packages"]) for s in state["scans"].values())} '
                  f'releases={len(state["releases"])} advisories={len(state["advisories"])} '
                  f'exposures={len(state["exposures"])} slots={slots} rows={len(expected)} '
                  f'history={len(state["history"])}->{len(state["history"]) + 1} '
                  f'state_bytes={sizes[0]}->{sizes[1]} response_bytes={sizes[2]}', flush=True)
            report('selector', selector)
            report('HTTP', http)
    return int(any(elapsed >= 1.0 for elapsed in http_times))


if __name__ == '__main__':
    raise SystemExit(main())
