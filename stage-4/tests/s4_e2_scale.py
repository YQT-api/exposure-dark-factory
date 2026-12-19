"""Opt-in fleet-scale planner verification: python3 -m tests.s4_e2_scale --samples 5."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter

from exposure_service import planning
from exposure_service.exposures import accepted_until, affected, reconcile
from exposure_service.http import Server
from exposure_service.store import Store, initial_state, prepare_state, state_snapshot, validate_state

DAY, SLOTS, ELIGIBLE = 179, 2, 180
ECO, OLD, FIX = 'wren', '1.0.0', '2.0.0'
HISTORY_DEP, HEAD_DEP = 'node-299', 'node-298'
PLAN_BODY = {'day': DAY, 'slots': SLOTS}
PLAN_PATH = '/plans'


def node(i):
    return f'node-{i:03}'


def package(i, version=OLD):
    return {'ecosystem': ECO, 'package': f'p{i:02}', 'version': version}


def advisory_id(i, j=0):
    return f'ADV-{i:02}-{j}'


def row(i, pkg=0):
    return {'deployment_id': node(i), **package(pkg, FIX)}


def seed():
    """Build only the day-zero image; all subsequent history goes through HTTP."""
    image = state_snapshot(initial_state({
        'feed_token': 'scale-feed', 'scanner_token': 'scale-scan', 'ops_token': 'scale-ops',
        'teams': [{'team_id': f'team-{i:02}', 'token': f'scale-team-{i:02}'} for i in range(20)],
        'deployments': [{'deployment_id': node(i), 'team_id': f'team-{i // 15:02}',
                         'criticality': 3 + i % 3, 'windows': [4 if i < ELIGIBLE else 5]}
                        for i in range(300)],
    }))
    for i in range(100):
        pkg = package(i)['package']
        for major in range(1, 31):
            release = package(i, f'{major}.0.0')
            image['releases'][f'{ECO}/{pkg}@{release["version"]}'] = {
                **release, 'day': 0, 'yanked': i == 3 and major > 1,
                'requires': [{'package': 'p03', 'range': {'introduced': FIX, 'fixed': None}}]
                if i == 2 and major > 1 else [],
            }
        for j in range(6):
            aid = advisory_id(i, j)
            # Four live objectives; the remainder exercise real catalog/range lookups.
            low, high = (OLD, FIX) if j == 0 and i in (0, 1, 2, 4) else (
                f'{24 + j}.0.0', f'{25 + j}.0.0')
            image['advisories'][aid] = {
                'advisory_id': aid, 'ecosystem': ECO, 'package': pkg,
                'ranges': [{'introduced': low, 'fixed': high}],
                'severity': 99 if i == 2 else 50, 'likelihood': 125,
                'published_day': 0, 'exploited_day': None,
            }
    for i in range(300):
        core = [package(0), package(1, OLD if i == 0 else FIX),
                package(2, OLD if i < 15 else FIX), package(3),
                package(4, OLD if node(i) == HISTORY_DEP else FIX)]
        other = [package(5 + (i * 25 + j) % 95) for j in range(25)]
        image['scans'][node(i)] = {'packages': sorted(core + other, key=lambda p: p['package']),
                                   'last_scan_day': 0}
    reconcile(image, 0)
    state = prepare_state(image)
    validate_state(state)
    return state


@contextmanager
def serving(store):
    with Server(('127.0.0.1', 0), store) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def exchange(port, method, path, token, body=None, key=None, *, timed=False):
    payload = None if body is None else json.dumps(body).encode()
    headers = {'Authorization': f'Bearer {token}'}
    if body is not None:
        headers.update({'Content-Type': 'application/json', 'Idempotency-Key': key})
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=90)
    try:
        start = perf_counter() if timed else None
        connection.request(method, path, payload, headers)
        response = connection.getresponse()
        data = response.read()
        return (response.status, data), None if start is None else perf_counter() - start
    except (OSError, http.client.HTTPException) as exc:
        if timed:
            print(f'HTTP failed after {perf_counter() - start:.6f}s: {exc}', flush=True)
        raise
    finally:
        connection.close()


def need(reply, status):
    assert reply[0] == status, reply
    return json.loads(reply[1])


def build(path):
    """Persist the fixture and verify what the late native scan changes."""
    store = Store(path)
    store.replace(seed())
    assert not store.state['moments']
    installed = store.state['scans']
    deploy_path = f'/deployments/{HISTORY_DEP}'

    with serving(store) as port:
        def scan(did, day, version, key):
            packages = [package(4, version) if p['package'] == 'p04' else p
                        for p in installed[did]['packages']]
            reply, _ = exchange(port, 'POST', f'/deployments/{did}/scans', 'scale-scan',
                                {'day': day, 'packages': packages}, key)
            observed = need(reply, 200)['deployment']
            assert observed['last_scan_day'] == day and len(observed['packages']) == 30

        def get(path):
            reply, _ = exchange(port, 'GET', path, 'scale-ops')
            need(reply, 200)
            return reply

        for block, day in enumerate(range(0, DAY + 1, 14)):
            scan(HISTORY_DEP, day, FIX if block % 2 == 0 else OLD, f'block-{block}')
        scan(HEAD_DEP, DAY, OLD, 'head-179')
        assert store.state['day'] == DAY
        corrected = deploy_path + '?as_of=172'
        frozen = f'/exposures?deployment_id={HISTORY_DEP}&as_of=14&known=14'
        before, pinned = get(corrected), get(frozen)
        scan(HISTORY_DEP, 172, OLD, 'late-172')
        after = get(corrected)
        for reply, day, version in ((before, 168, FIX), (after, 172, OLD)):
            observed = need(reply, 200)['deployment']
            assert observed['last_scan_day'] == day and package(4, version) in observed['packages']
        assert [(r['advisory_id'], r['opened_day']) for r in need(pinned, 200)['exposures']] == [
            (advisory_id(0), 0), (advisory_id(4), 14),
        ]
        assert before != after and get(frozen) == pinned
        reply, _ = exchange(port, 'POST', '/acceptances', 'scale-team-00',
                            {'deployment_id': node(0), 'advisory_id': advisory_id(1),
                             'until': DAY + 7, 'day': DAY}, 'coverage-179')
        need(reply, 201)

    reopened = Store(path).state
    assert reopened == store.state
    return reopened


def verify_fleet(state):
    config = state['config']
    deployments = {d['deployment_id']: d for d in config['deployments']}
    installed = state['scans']
    advisories = state['advisories']
    releases = state['releases']
    assert (len(config['teams']), len(deployments), len(releases), len(advisories)) == (20, 300, 3000, 600)
    pairs = Counter((r['ecosystem'], r['package']) for r in releases.values())
    assert len(pairs) == 100 and set(pairs.values()) == {30}
    assert set(installed) == set(deployments)
    assert {len(s['packages']) for s in installed.values()} == {30}
    assert set(pairs) == {(p['ecosystem'], p['package']) for s in installed.values() for p in s['packages']}
    assert not state['plans'] and state['day'] == DAY and SLOTS > 0
    eligible = {did for did, d in deployments.items() if DAY % 7 in d['windows']}
    assert eligible == {node(i) for i in range(ELIGIBLE)} and not state['freezes']
    assert [m['day'] for m in state['moments']] == [*range(0, DAY + 1, 14), DAY, 172, DAY]

    # Count live deployment/advisory pairs from current inventory and ranges.
    by_package = defaultdict(list)
    for aid, advisory in advisories.items():
        by_package[(advisory['ecosystem'], advisory['package'])].append(aid)
    opened = {(did, aid) for did, s in installed.items() for p in s['packages']
              for aid in by_package[p['ecosystem'], p['package']]
              if affected(advisories[aid], p['version'])}
    covered = {(did, aid) for did, aid in opened if accepted_until(state, did, aid, DAY) is not None}
    closable = {(did, aid) for did, aid in opened - covered if did in eligible and aid == advisory_id(0)}
    assert covered == {(node(0), advisory_id(1))}
    assert len({did for did, _ in closable}) == len(eligible) >= 150
    return {'open': len(opened), 'accepted': len(covered), 'uncovered': len(opened - covered),
            'eligible': len(eligible), 'eligible_with_closable_uncovered': len(closable)}


def verify_rows(state, upgrades):
    assert upgrades == [row(i) for i in range(ELIGIBLE)], upgrades
    by_deployment = defaultdict(list)
    for upgrade in upgrades:
        by_deployment[upgrade['deployment_id']].append(upgrade)
    slots = {(u['ecosystem'], u['package'], u['version']) for u in upgrades}
    assert len(slots) == 1 < len(upgrades) and len(slots) <= SLOTS
    for did in state['scans']:
        assert planning.combined_requirements_hold(state, did, by_deployment[did])
    advisory = state['advisories'][advisory_id(0)]
    assert affected(advisory, OLD) and not affected(advisory, FIX)
    return len(slots)


def verify_controls(state):
    without = {**state, 'acceptances': {}}
    eligible_fix = row(0, 1)
    accepted = state['advisories'][advisory_id(1)]
    assert affected(accepted, OLD) and not affected(accepted, FIX)
    assert planning.combined_requirements_hold(state, node(0), [eligible_fix])
    fresh = planning.select_upgrades(without, DAY, SLOTS)
    assert fresh == [row(0), eligible_fix, *(row(i) for i in range(1, ELIGIBLE))]

    blocked = row(0, 2)
    assert not planning.combined_requirements_hold(state, node(0), [blocked])
    release_key = f'{ECO}/p02@{FIX}'
    releases = dict(state['releases'])
    releases[release_key] = {**releases[release_key], 'requires': []}
    fresh = planning.select_upgrades({**state, 'releases': releases}, DAY, SLOTS)
    assert blocked in fresh


def sample(source, path, baseline, key, *, timed=False):
    # Each request receives a separate persisted store and a normal startup load.
    shutil.copyfile(source, path)
    store = Store(path)
    pre = store.state
    assert pre == baseline
    initial_bytes = path.stat().st_size
    assert not pre['plans'] and len(pre['idempotency']) == len(pre['moments'])
    with serving(store) as port:
        reply, elapsed = exchange(port, 'POST', PLAN_PATH, 'scale-ops', PLAN_BODY, key, timed=timed)
    if timed:
        print(f'{key}: HTTP {elapsed:.6f}s status={reply[0]} bytes={len(reply[1])}', flush=True)
    plan = need(reply, 201)['plan']
    assert plan['day'] == DAY and plan['slots'] == SLOTS
    slots_used = verify_rows(pre, plan['upgrades'])
    post_bytes = path.stat().st_size
    reopened = Store(path)
    post = reopened.state
    assert post['plans'] == {str(DAY): plan} and post['scans'] == pre['scans']
    assert post['moments'][:-1] == pre['moments'] and post['history'][:-1] == pre['history']
    moment = post['moments'][-1]
    replay_key = json.dumps([['ops', None], key], separators=(',', ':'))
    assert moment == {'day': DAY, 'position': len(pre['moments']), 'replay_key': replay_key}
    assert post['history'][-1]['day'] == DAY and post['history'][-1]['state']['plans'] == post['plans']
    assert replay_key not in pre['idempotency']
    assert post['idempotency'][replay_key]['request'] == {'path': PLAN_PATH, 'body': PLAN_BODY}
    assert len(post['idempotency']) == len(pre['idempotency']) + 1
    with serving(reopened) as port:
        replay, _ = exchange(port, 'POST', PLAN_PATH, 'scale-ops', PLAN_BODY, key)
    assert replay == reply and reopened.state == post and path.stat().st_size == post_bytes

    selector = None
    if timed:
        start = perf_counter()
        selected = planning.select_upgrades(pre, DAY, SLOTS)
        selector = perf_counter() - start
        assert selected == plan['upgrades']
        print(f'{key}: selector {selector:.6f}s', flush=True)
    return reply, elapsed, selector, {
        'slots': (SLOTS, slots_used), 'rows': len(plan['upgrades']),
        'moments': (len(pre['moments']), len(post['moments'])),
        'snapshots': (len(pre['history']), len(post['history'])),
        'state_bytes': (initial_bytes, post_bytes), 'response_bytes': len(reply[1]),
    }


def context(directory):
    """Use process limits on Linux; report the resources actually available."""
    affinity_before = affinity = None
    memory_limit = None
    cap = 3 * 1024 ** 3
    try:
        affinity_before = sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, affinity_before[:2])
        affinity = sorted(os.sched_getaffinity(0))
    except (AttributeError, OSError) as exc:
        print(f'Cannot apply CPU affinity: {exc}', flush=True)
    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (min([cap, *(n for n in (soft, hard) if n >= 0)]), hard))
        memory_limit = resource.getrlimit(resource.RLIMIT_AS)[0]
    except (ImportError, OSError, ValueError) as exc:
        print(f'Cannot apply address-space limit: {exc}', flush=True)

    def first(path, prefix=''):
        try:
            return next((line for line in Path(path).read_text().splitlines() if line.startswith(prefix)), None)
        except OSError:
            return None

    fs = os.statvfs(directory)
    cgroup = Path('/sys/fs/cgroup')
    print(f'Python {platform.python_version()} on {platform.platform()}; {first("/proc/cpuinfo", "model name")}')
    print(f'CPU logical={os.cpu_count()} affinity_before={affinity_before} affinity_used={affinity}; '
          f'cgroup cpu.max={first(cgroup / "cpu.max")}')
    print(f'{first("/proc/meminfo", "MemTotal:")} RLIMIT_AS={memory_limit} bytes; '
          f'cgroup memory.max={first(cgroup / "memory.max")}')
    print(f'filesystem path={directory} type={filesystem(directory)} block_bytes={fs.f_frsize} '
          f'available_bytes={fs.f_bavail * fs.f_frsize}')
    equivalent = len(affinity or ()) == 2 and memory_limit == cap
    print('Judge envelope: ' + ('2 CPUs and 3 GiB process caps applied (affinity and RLIMIT_AS)'
                                if equivalent else 'outside 2 vCPU / 3 GiB process caps'), flush=True)


def filesystem(directory):
    try:
        mounts = Path('/proc/self/mountinfo').read_text().splitlines()
    except OSError:
        return 'unknown'
    candidates = []
    for line in mounts:
        left, right = line.split(' - ', 1)
        mount = Path(left.split()[4].replace(r'\040', ' '))
        if mount == directory or mount in directory.parents:
            candidates.append((len(mount.parts), right.split()[0]))
    return max(candidates, default=(0, 'unknown'))[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=5)
    args = parser.parse_args()
    if args.samples < 5:
        parser.error('at least five serial samples are required')
    with TemporaryDirectory(prefix='s4e2a-') as tmp:
        directory = Path(tmp).resolve()
        context(directory)
        source = directory / 'pre-plan.json'
        baseline = build(source)
        print(f'fleet={verify_fleet(baseline)}', flush=True)
        print(f'native_moment_days={dict(sorted(Counter(m["day"] for m in baseline["moments"]).items()))}; '
              f'snapshot_days={dict(sorted(Counter(s["day"] for s in baseline["history"]).items()))}', flush=True)
        verify_controls(baseline)
        http_times, selector_times = [], []
        expected = None
        for i in range(1, args.samples + 1):
            key = f'fresh-{i}'
            reply, elapsed, selector, facts = sample(source, directory / f'{key}.json', baseline, key, timed=True)
            if expected is None:
                expected = reply
                print(f'plan={facts}', flush=True)
            assert expected == reply, f'fresh status/body mismatch in {key}'
            http_times.append(elapsed)
            selector_times.append(selector)
        for name, timings in (('HTTP', http_times), ('selector', selector_times)):
            print(f'{name} seconds min/median/max = {min(timings):.6f}/{median(timings):.6f}/{max(timings):.6f}')
        if any(t >= 1.0 for t in http_times):
            print('HTTP gate unmet: every fresh durable request must be < 1.000 s')
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
