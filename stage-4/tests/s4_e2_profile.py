"""Opt-in profiling of the durable fleet request: python3 -m tests.s4_e2_profile."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
import stat
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from exposure_service import http, mutations, store
from tests import s4_e2_scale as scale


MUTATION = ('candidate_copy', 'selector', 'snapshot')
PERSISTENCE = ('state_json', 'write', 'flush', 'file_fsync', 'atomic_replace', 'directory_fsync')


class Trace:
    def __init__(self):
        self.spans = defaultdict(list)
        self.responses = []
        self.bytes_written = None

    def call(self, phase, operation, *args, **kwargs):
        start = perf_counter()
        try:
            return operation(*args, **kwargs)
        finally:
            self.spans[phase].append((start, perf_counter()))

    def wrap(self, phase, operation):
        def measured(*args, **kwargs):
            return self.call(phase, operation, *args, **kwargs)
        return measured

    def verify(self, elapsed, post_bytes):
        counts = {name: len(spans) for name, spans in self.spans.items()}
        expected = dict.fromkeys((*MUTATION, 'store_replace', *PERSISTENCE), 1)
        assert counts == expected, counts
        assert [status for status, _ in self.responses] == [201], self.responses
        assert self.bytes_written == post_bytes, (self.bytes_written, post_bytes)
        spans = {name: entries[0] for name, entries in self.spans.items()}
        replace_start, replace_end = spans['store_replace']
        response_at = self.responses[0][1]
        ordered = [*(spans[name] for name in MUTATION), (replace_start, replace_start),
                   *(spans[name] for name in PERSISTENCE), (replace_end, replace_end),
                   (response_at, response_at)]
        assert all(start <= end for start, end in ordered), ordered
        assert all(left[1] <= right[0] for left, right in zip(ordered, ordered[1:])), ordered
        assert response_at - spans['candidate_copy'][0] <= elapsed

        duration = {name: end - start for name, (start, end) in spans.items()}
        write_flush = spans['flush'][1] - spans['write'][0]
        disk_phases = dict(state_json=duration['state_json'], write_flush=write_flush,
                           **{name: duration[name] for name in PERSISTENCE[3:]})
        mutation_phases = {name: duration[name] for name in MUTATION}
        replace_total = duration['store_replace']
        replace_other = replace_total - sum(disk_phases.values())
        http_other = elapsed - replace_total - sum(mutation_phases.values())
        assert replace_other >= 0 and http_other >= 0, (replace_other, http_other)
        # The write and flush subspans are detail within write_flush, not
        # additional costs in the two remainder calculations.
        return dict(http=elapsed, **mutation_phases, store_replace=replace_total,
                    **disk_phases, write=duration['write'], flush=duration['flush'],
                    replace_other=replace_other, http_other=http_other), counts


class ModuleProbe:
    """Override an imported module reference without patching the stdlib globally."""

    def __init__(self, module, **overrides):
        self.module = module
        self.__dict__.update(overrides)

    def __getattr__(self, name):
        return getattr(self.module, name)


class StreamProbe:
    def __init__(self, stream, trace):
        self.stream = stream
        self.trace = trace

    def __enter__(self):
        self.entered = self.stream.__enter__()
        return self

    def __exit__(self, *exc):
        return self.stream.__exit__(*exc)

    def write(self, data):
        written = self.trace.call('write', self.entered.write, data)
        self.trace.bytes_written = written
        return written

    def flush(self):
        return self.trace.call('flush', self.entered.flush)

    def fileno(self):
        return self.entered.fileno()


@contextmanager
def probe_fresh_exchange(trace):
    real_os = store.os
    real_send_response = http.Handler.send_response

    def fdopen(*args, **kwargs):
        return StreamProbe(real_os.fdopen(*args, **kwargs), trace)

    def fsync(fd):
        # A directory open can reuse the temporary file's descriptor number.
        mode = stat.S_IFMT(real_os.fstat(fd).st_mode)
        phase = {stat.S_IFREG: 'file_fsync', stat.S_IFDIR: 'directory_fsync'}.get(mode, 'unexpected_fsync')
        return trace.call(phase, real_os.fsync, fd)

    def send_response(handler, code, message=None):
        trace.responses.append((code, perf_counter()))
        return real_send_response(handler, code, message)

    # Time the whole plan candidate helper once, including the detached head
    # and shallow history containers, but not the separate snapshot or body copy.
    copy_candidate = trace.wrap('candidate_copy', mutations._copy_plan_candidate)
    with (
        patch.multiple(mutations, _copy_plan_candidate=copy_candidate,
                       state_snapshot=trace.wrap('snapshot', mutations.state_snapshot)),
        patch.object(http, 'select_upgrades', trace.wrap('selector', http.select_upgrades)),
        patch.object(http.Handler, 'send_response', send_response),
        patch.object(store.Store, 'replace', trace.wrap('store_replace', store.Store.replace)),
        patch.multiple(store, json=ModuleProbe(store.json, dumps=trace.wrap('state_json', store.json.dumps)),
                       os=ModuleProbe(real_os, fdopen=fdopen, fsync=fsync,
                                      replace=trace.wrap('atomic_replace', real_os.replace))),
    ):
        yield


def profile_sample(source, path, baseline, key):
    trace = Trace()
    original_exchange = scale.exchange
    calls = 0

    def exchange(*args, timed=False):
        nonlocal calls
        assert not timed and args[1:] == ('POST', scale.PLAN_PATH, 'scale-ops', scale.PLAN_BODY, key)
        calls += 1
        if calls == 1:
            with probe_fresh_exchange(trace):
                return original_exchange(*args, timed=True)
        assert calls == 2
        return original_exchange(*args)

    # Reuse the original copy, normal load, legality, reopen and replay checks.
    # The interceptor is active for both exchanges, but probes only the fresh one.
    with patch.object(scale, 'exchange', exchange):
        reply, elapsed, standalone, facts = scale.sample(source, path, baseline, key)
    assert calls == 2 and elapsed is not None and standalone is None
    timings, counts = trace.verify(elapsed, facts['state_bytes'][1])
    return reply, facts, timings, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=5)
    args = parser.parse_args()
    if args.samples < 5:
        parser.error('at least five serial samples are required')
    if not __debug__:
        parser.error('fixture and phase checks require assertions')
    with TemporaryDirectory(prefix='s4e2a-profile-') as tmp:
        directory = Path(tmp).resolve()
        scale.context(directory)
        source = directory / 'pre-plan.json'
        baseline = scale.build(source)
        print(f'fleet={scale.verify_fleet(baseline)}', flush=True)
        moment_days = Counter(m['day'] for m in baseline['moments'])
        snapshot_days = Counter(s['day'] for s in baseline['history'])
        assert moment_days == snapshot_days
        print(f'native_moment_days={dict(sorted(moment_days.items()))}; '
              f'snapshot_days={dict(sorted(snapshot_days.items()))}', flush=True)
        scale.verify_controls(baseline)
        control, _, _, control_facts = scale.sample(source, directory / 'control.json', baseline, 'control')
        print(f'uninstrumented control: status={control[0]} plan={control_facts}', flush=True)
        all_times = defaultdict(list)
        for i in range(1, args.samples + 1):
            key = f'fresh-{i}'
            reply, facts, timings, counts = profile_sample(source, directory / f'{key}.json', baseline, key)
            assert reply == control, f'profile status/body differs from control: {key}'
            before, after = facts['state_bytes']
            print(f'{key}: status={reply[0]} response_bytes={facts["response_bytes"]} state_bytes={before}->{after} '
                  + ' '.join(f'{k}={v:.6f}' for k, v in timings.items()), flush=True)
            if i == 1:
                print(f'Calls in every sample (checked): {counts}; send_response(201)=1', flush=True)
            for name, timing in timings.items():
                all_times[name].append(timing)
        print('Seconds (min / median / max):')
        for name, times in all_times.items():
            print(f'{name}: {min(times):.6f} / {median(times):.6f} / {max(times):.6f}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
