"""4C2a: durable request order, replay, and independent legacy floors."""
import copy
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest

from exposure_service.store import Store
from tests import test_s1b_mutations as mutations
from tests.test_foundation import config


class DurableMomentTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req

    def export(self):
        status, document = self.req("GET", "/_test/export")
        self.assertEqual(status, 200)
        return document

    def reopen(self):
        self.server.store = self.store = Store(self.store.path)

    def transfer(self, document):
        different = config()
        different["deployments"][0]["criticality"] = 1
        self.assertEqual(self.req("POST", "/_test/reset", different), (204, None))
        self.assertEqual(self.req("POST", "/_test/import", document), (204, None))
        self.reopen()

    def release(self, day, pkg="pkg", version="1.0.0"):
        return "/releases", {"day": day, "package": pkg, "version": version}, "feed", f"rel-{pkg}-{version}"

    def scan(self, day, pkg="pkg", key="scan"):
        return "/deployments/dep/scans", {"day": day, "packages": [
            {"package": pkg, "version": "1.0.0"}]}, "scanner", key

    def publish(self, day=3):
        return "/advisories", {"advisory_id": "ADV", "package": "pkg", "day": day,
                              "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                              "severity": 90, "likelihood": 100}, "feed", "publish"

    def post(self, request, status, client=None):
        client = self.req if client is None else client
        result = client("POST", *request, raw_response=True)
        self.assertEqual(result[0], status, result)
        return result

    def views(self, client, day=None):
        suffix = "" if day is None else f"?as_of={day}"
        responses = tuple(client("GET", path + suffix, token="ops", raw_response=True)
                          for path in ("/exposures", "/summary", "/deployments/dep"))
        self.assertEqual([status for status, _ in responses], [200, 200, 200], responses)
        return tuple(body for _, body in responses)

    def assert_floors(self, document, scan, known, history):
        self.assertEqual((document["scan_floor"], document["known_floor"], document["history_floor"]),
                         (scan, known, history))

    def assert_legacy(self, legacy):
        self.assertEqual(legacy["format"], 1)
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        imported = self.export()
        self.assertEqual(imported["format"], 2)
        self.assert_floors(imported, legacy["day"], legacy["day"], legacy["history_floor"])
        self.assertEqual(imported["moments"], [])
        self.assertEqual(imported["history"], legacy["history"])
        self.assertEqual(imported["idempotency"], legacy["idempotency"])
        self.assertEqual(imported["baseline"], {
            "state": {k: v for k, v in legacy.items() if k not in ("history", "history_floor")},
            "history_count": len(legacy["history"]),
        })
        self.assertEqual(json.loads(self.store.path.read_bytes()), imported)
        return imported

    def test_native_moments_and_current_historical_reads_survive_restart_and_transfer(self):
        cfg = config()
        cfg["deployments"][0]["windows"] = list(range(7))
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
        reset = self.export()
        self.assertEqual(reset["format"], 2)
        self.assertEqual(reset["moments"], [])
        self.assertEqual(reset["baseline"]["state"]["config"], cfg)
        self.assertEqual(reset["baseline"]["history_count"], 0)
        flag = "/advisories/ADV/exploited", {"day": 5, "since": 3}, "feed", "flag"
        amend = "/advisories/ADV/amendments", {"day": 3, "severity": 85}, "feed", "amend"
        plan = "/plans", {"day": 5, "slots": 1}, "ops", "plan"
        requests = [(self.release(1), 201), (self.release(1, version="2.0.0"), 201),
                    (self.scan(2), 200), (self.publish(), 201), (amend, 200), (flag, 200), (plan, 201)]
        responses = [self.post(request, status) for request, status in requests]
        self.assertEqual(json.loads(responses[-1][1])["plan"]["upgrades"], [
            {"deployment_id": "dep", "package": "pkg", "ecosystem": "plain", "version": "2.0.0"}])
        document = self.export()
        self.assertEqual(document["day"], 5)
        self.assert_floors(document, 0, 0, 0)
        self.assertEqual(document["baseline"], reset["baseline"])
        self.assertEqual(json.loads(self.store.path.read_bytes()), document)
        self.assertEqual([(m["day"], m["position"]) for m in document["moments"]],
                         [(1, 0), (1, 1), (2, 2), (3, 3), (3, 4), (5, 5), (5, 6)])
        for moment, ((path, body, _, key), _), (status, raw) in zip(document["moments"], requests, responses):
            self.assertEqual(set(moment), {"day", "position", "replay_key"})
            self.assertEqual(json.loads(moment["replay_key"])[1], key)
            record = document["idempotency"][moment["replay_key"]]
            self.assertEqual(record["request"]["path"], path)
            self.assertEqual(record["request"]["body"]["day"], body["day"])
            self.assertEqual(record["response"], {"status": status, "body": raw.decode()})
        scan_record = document["idempotency"][document["moments"][2]["replay_key"]]
        self.assertEqual(scan_record["request"]["body"]["packages"], [
            {"package": "pkg", "version": "1.0.0", "ecosystem": "plain"}])
        flag_record = document["idempotency"][document["moments"][5]["replay_key"]]
        self.assertEqual(flag_record["request"]["body"], {"day": 5, "since": 3})
        current, earlier = self.views(self.req), self.views(self.req, 3)
        self.assertEqual(json.loads(earlier[1])["open_exposures"], 1)
        self.assertEqual(json.loads(earlier[1])["day"], 3)
        self.assertNotEqual(current[1], earlier[1])
        for transition in (self.reopen, lambda: self.transfer(document)):
            transition()
            self.assertEqual(self.export(), document)
            self.assertEqual(self.views(self.req), current)
            self.assertEqual(self.views(self.req, 3), earlier)
            for (request, status), expected in zip(requests, responses):
                self.assertEqual(self.post(request, status), expected)
            self.assertEqual(self.export(), document)

    def test_moment_acceptance_order_can_differ_from_effective_order(self):
        self.post(self.release(2), 201)
        self.post(self.scan(3), 200)
        self.post(self.release(4, "clock"), 201)
        fixture = self.export()
        # Keep the effective snapshots, but model the day-3 scan arriving last.
        fixture["moments"] = [fixture["moments"][i] for i in (0, 2, 1)]
        for position, moment in enumerate(fixture["moments"]):
            moment["position"] = position
        self.transfer(fixture)
        persisted = self.export()
        self.assertEqual(persisted, fixture)
        moments = persisted["moments"]
        self.assertEqual([(m["day"], m["position"]) for m in moments], [(2, 0), (4, 1), (3, 2)])
        self.assertEqual([(m["day"], m["position"]) for m in sorted(
            moments, key=lambda m: (m["day"], m["position"]))], [(2, 0), (3, 2), (4, 1)])
        self.assertEqual(persisted["idempotency"][moments[2]["replay_key"]]["request"]["path"],
                         "/deployments/dep/scans")
        cutoff = next(i for i, m in enumerate(moments) if m["day"] > 3)
        self.assertEqual([m["day"] for m in moments[:cutoff]], [2])

    def test_replay_conflict_invalid_and_durable_refusal_do_not_advance(self):
        success = self.release(2)
        saved = self.post(success, 201)
        baseline = self.export()
        disk = self.store.path.read_bytes()
        self.assertEqual(self.post(success, 201), saved)
        path, body, token, key = success
        conflict = (path, {**body, "day": 9}, token, key)
        self.assertEqual(json.loads(self.post(conflict, 409)[1])["error"]["code"], "idempotency_key_reuse")
        invalid = (path, {**body, "day": 9, "version": "bad version"}, token, "invalid")
        self.assertEqual(json.loads(self.post(invalid, 422)[1])["error"]["code"], "validation_failed")
        self.assertEqual(self.export(), baseline)
        self.assertEqual(self.store.path.read_bytes(), disk)

        refusal = self.scan(9, "unknown", "refuse")
        refused = self.post(refusal, 409)
        self.assertEqual(json.loads(refused[1])["error"]["code"], "unknown_release")
        after = self.export()
        self.assertEqual(after["day"], 2)
        self.assertEqual(after["moments"], baseline["moments"])
        keys = after["idempotency"].keys() - baseline["idempotency"].keys()
        self.assertEqual(len(keys), 1)
        record = after["idempotency"][next(iter(keys))]
        self.assertEqual(record["response"], {"status": 409, "body": refused[1].decode()})
        self.assertEqual({**after, "idempotency": baseline["idempotency"]}, baseline)
        self.assertEqual(json.loads(self.store.path.read_bytes()), after)
        # The formerly unknown package now exists, but the original refusal is immutable.
        self.post(self.release(4, "unknown"), 201)
        self.post(self.release(18, "clock"), 201)
        before_stale = self.export()
        stale = self.post(self.scan(3, key="stale"), 409)
        self.assertEqual(json.loads(stale[1])["error"]["code"], "stale_time")
        document = self.export()
        self.assertEqual({**document, "idempotency": before_stale["idempotency"]}, before_stale)
        for transition in (self.reopen, lambda: self.transfer(document)):
            transition()
            disk = self.store.path.read_bytes()
            self.assertEqual(self.post(refusal, 409), refused)
            self.assertEqual(self.export(), document)
            self.assertEqual(self.store.path.read_bytes(), disk)

    def test_native_reset_and_positive_advisory_free_exports_keep_zero_floors(self):
        for day in (0, 4):
            with self.subTest(day=day):
                if day:
                    self.post(self.release(day), 201)
                document = self.export()
                self.assertEqual(document["format"], 2)
                self.assertEqual(document["day"], day)
                self.assertEqual(document["advisories"], {})
                self.assertEqual(len(document["moments"]), int(bool(day)))
                self.assert_floors(document, 0, 0, 0)
                self.transfer(document)
                self.assertEqual(self.export(), document)

    def test_genuine_stage3_reset_and_positive_advisory_free_exports_are_legacy(self):
        old = self.stage3_client()
        for day in (0, 4):
            with self.subTest(day=day):
                if day:
                    self.post(self.release(day), 201, old)
                legacy = json.loads(old("GET", "/_test/export", raw_response=True)[1])
                self.assertEqual(legacy["day"], day)
                self.assertEqual(legacy["advisories"], {})
                imported = self.assert_legacy(legacy)
                self.reopen()
                self.assertEqual(self.export(), imported)

    def test_pre_marker_stage4_uses_import_day_and_keeps_amendment_history(self):
        self.post(self.publish(), 201)
        amend = "/advisories/ADV/amendments", {"day": 5, "severity": 50}, "feed", "amend"
        response = self.post(amend, 200)
        legacy = self.export()
        legacy["format"] = 1
        for field in ("baseline", "moments", "scan_floor", "known_floor"):
            del legacy[field]
        from_legacy = self.assert_legacy(legacy)
        self.assert_floors(from_legacy, 5, 5, 0)
        self.assertEqual(self.post(amend, 200), response)
        status, body = self.req("GET", "/advisories/ADV", token="ops")
        self.assertEqual((status, body["advisory"]["amended_day"]), (200, 5))

    def test_stage3_history_and_replay_survive_growth_restart_and_transfer(self):
        old = self.stage3_client()
        change = "/deployments/dep/changes", {"day": 6, "criticality": 2}, "ops", "change"
        requests = [(self.release(1), 201), (self.scan(2), 200), (self.publish(), 201), (change, 200)]
        responses = [self.post(request, status, old) for request, status in requests]
        legacy = json.loads(old("GET", "/_test/export", raw_response=True)[1])
        self.assertEqual(legacy["day"], 6)
        early, current = self.views(old, 3), self.views(old)
        self.assertEqual(json.loads(early[1])["open_exposures"], 1)
        self.assertNotEqual(json.loads(early[2]), json.loads(current[2]))
        imported = self.assert_legacy(legacy)
        for day, expected in ((3, early), (None, current)):
            legacy_views = tuple(map(json.loads, expected))
            for row in legacy_views[0]["exposures"]:
                row["accepted_until"] = None
            self.assertEqual(tuple(map(json.loads, self.views(self.req, day))), legacy_views)
        early = self.views(self.req, 3)
        status, body = self.req("GET", "/advisories/ADV", token="ops")
        self.assertEqual(status, 200)
        self.assertIsNone(body["advisory"]["amended_day"])
        self.assertIsNone(body["advisory"]["withdrawn_day"])
        for (request, status), expected in zip(requests, responses):
            self.assertEqual(self.post(request, status), expected)
        new = self.release(8, "clock")
        requests.append((new, 201))
        responses.append(self.post(new, 201))
        continued = self.export()
        self.assertEqual(continued["day"], 8)
        self.assertEqual(continued["baseline"], imported["baseline"])
        self.assertEqual(continued["history"][:-1], legacy["history"])
        self.assertEqual([(m["day"], m["position"]) for m in continued["moments"]], [(8, 0)])
        self.assert_floors(continued, 6, 6, 0)
        grown_views = self.views(self.req)
        for transition in (self.reopen, lambda: self.transfer(continued)):
            transition()
            self.assertEqual(self.export(), continued)
            self.assertEqual(self.views(self.req, 3), early)
            self.assertEqual(self.views(self.req), grown_views)
            for (request, status), expected in zip(requests, responses):
                self.assertEqual(self.post(request, status), expected)
            self.assertEqual(self.export(), continued)

    def test_malformed_metadata_leaves_export_and_state_file_bytes_unchanged(self):
        self.post(self.release(2), 201)
        self.post(self.release(4, "clock"), 201)
        document = self.export()
        before = self.req("GET", "/_test/export", raw_response=True)
        disk = self.store.path.read_bytes()
        cases = {
            "unknown format": lambda d: d.update(format=99),
            "missing metadata": lambda d: d.pop("baseline"),
            "malformed history": lambda d: d.update(history={}),
            "boolean scan floor": lambda d: d.update(scan_floor=False),
            "future known floor": lambda d: d.update(known_floor=5),
            "floor differs from baseline": lambda d: d.update(known_floor=1),
            "bad baseline split": lambda d: d["baseline"].update(history_count=1),
            "moment below floor": lambda d: d["moments"][0].update(day=-1),
            "day differs from request": lambda d: d["moments"][0].update(day=3),
            "out of order position": lambda d: d["moments"].reverse(),
            "broken replay reference": lambda d: d["moments"][0].update(replay_key="missing"),
            "missing successful moment": lambda d: d["moments"].clear(),
        }
        for name, modify in cases.items():
            with self.subTest(name=name):
                candidate = copy.deepcopy(document)
                modify(candidate)
                status, payload = self.req("POST", "/_test/import", candidate)
                self.assertEqual((status, payload["error"]["code"]), (422, "validation_failed"))
                self.assertEqual(self.req("GET", "/_test/export", raw_response=True), before)
                self.assertEqual(self.store.path.read_bytes(), disk)

    def test_invalid_moment_inputs_or_missing_snapshots_leave_state_unchanged(self):
        self.post(self.release(1), 201)
        self.post(self.scan(2), 200)
        self.post(self.publish(), 201)
        self.post(self.release(4, "clock"), 201)
        document = self.export()
        before = self.req("GET", "/_test/export", raw_response=True)
        disk = self.store.path.read_bytes()

        def earlier_summary():
            return self.req("GET", "/summary?as_of=3", token="ops", raw_response=True)

        earlier = earlier_summary()
        self.assertEqual(earlier[0], 200)
        self.assertEqual(json.loads(earlier[1])["open_exposures"], 1)
        self.assertEqual(json.loads(earlier[1])["day"], 3)

        def request(candidate, position=0):
            key = candidate["moments"][position]["replay_key"]
            return candidate["idempotency"][key]["request"]

        def rename_replay_key(candidate, key):
            first = candidate["moments"][0]
            candidate["idempotency"][key] = candidate["idempotency"].pop(first["replay_key"])
            first["replay_key"] = key

        def substitute_snapshot(candidate):
            snapshots = candidate["history"]
            snapshots[2] = snapshots[3]

        cases = {
            "unreadable replay key": lambda d: rename_replay_key(d, "not-a-replay-key"),
            "noncanonical replay key": lambda d: rename_replay_key(d, '[ ["feed", null], "rel-pkg-1.0.0"]'),
            "wrong caller for release": lambda d: rename_replay_key(d, '[["scanner",null],"retry"]'),
            "empty retry key": lambda d: rename_replay_key(d, '[["feed",null],""]'),
            "missing release package": lambda d: request(d)["body"].pop("package"),
            "unknown timed mutation": lambda d: request(d).update(path="/not-a-timed-mutation"),
            "unnormalized scan package": lambda d: request(d, 1)["body"]["packages"][0].pop("ecosystem"),
            "empty snapshot history": lambda d: d["history"].clear(),
            "missing day-3 snapshot": lambda d: d["history"].pop(2),
            "repeated day-4 snapshot": substitute_snapshot,
        }
        for name, modify in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.req("POST", "/_test/import", document), (204, None))
                candidate = copy.deepcopy(document)
                modify(candidate)
                status, payload = self.req("POST", "/_test/import", candidate)
                self.assertEqual((status, (payload or {}).get("error", {}).get("code")),
                                 (422, "validation_failed"))
                self.assertEqual(self.req("GET", "/_test/export", raw_response=True), before)
                self.assertEqual(self.store.path.read_bytes(), disk)
                self.assertEqual(earlier_summary(), earlier)

    def test_native_import_rejects_inconsistent_success_snapshots_and_replay(self):
        release = self.release(1)
        released = self.post(release, 201)
        self.post(self.scan(2), 200)
        self.post(self.publish(), 201)
        self.post(("/advisories/ADV/withdrawal", {"day": 3}, "feed", "withdraw"), 200)
        change = "/deployments/dep/changes", {"day": 4, "windows": [1, 2]}, "ops", "change"
        self.post(change, 200)
        document = self.export()
        release_key = document["moments"][0]["replay_key"]
        change_key = document["moments"][-1]["replay_key"]
        before = self.req("GET", "/_test/export", raw_response=True)
        disk = self.store.path.read_bytes()

        def earlier_summary():
            return self.req("GET", "/summary?as_of=3", token="ops", raw_response=True)

        earlier = earlier_summary()
        self.assertEqual(earlier[0], 200)
        self.assertEqual(json.loads(earlier[1])["open_exposures"], 0)
        self.assertEqual(json.loads(earlier[1])["day"], 3)

        def swap_snapshots(candidate):
            history = candidate["history"]
            history[2], history[3] = history[3], history[2]

        def duplicate_snapshot(candidate, source, target):
            candidate["history"][target] = copy.deepcopy(candidate["history"][source])

        def change_release_package(candidate):
            candidate["idempotency"][release_key]["request"]["body"]["package"] = "different"

        def later_replay(candidate, key):
            return candidate["history"][-1]["state"]["idempotency"][key]

        def change_later_cached_bytes(candidate):
            later_replay(candidate, release_key)["response"]["body"] += " "

        def change_later_day(candidate, day):
            later_replay(candidate, release_key)["request"]["body"]["day"] = day

        def change_later_window(candidate):
            later_replay(candidate, change_key)["request"]["body"]["windows"][0] = True

        cases = {
            "swap same-day snapshots": swap_snapshots,
            "discard withdrawal snapshot": lambda d: duplicate_snapshot(d, 2, 3),
            "discard publication snapshot": lambda d: duplicate_snapshot(d, 3, 2),
            "change only the referenced release request": change_release_package,
            "change only a later copy of cached response bytes": change_later_cached_bytes,
            "change a later request day to a boolean": lambda d: change_later_day(d, True),
            "change a later request day to a float": lambda d: change_later_day(d, 1.0),
            "change a later request window to a boolean": change_later_window,
        }
        for name, modify in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.req("POST", "/_test/import", document), (204, None))
                candidate = copy.deepcopy(document)
                modify(candidate)
                status, payload = self.req("POST", "/_test/import", candidate)
                self.assertEqual((status, (payload or {}).get("error", {}).get("code")),
                                 (422, "validation_failed"))
                self.assertEqual(self.req("GET", "/_test/export", raw_response=True), before)
                self.assertEqual(self.store.path.read_bytes(), disk)
                self.assertEqual(earlier_summary(), earlier)
                self.assertEqual(self.post(release, 201), released)

    def test_native_import_accepts_reordered_snapshot_request_keys(self):
        self.post(self.release(1), 201)
        scan = self.scan(2)
        scanned = self.post(scan, 200)
        document = self.export()
        scan_key = document["moments"][-1]["replay_key"]
        replay = document["history"][-1]["state"]["idempotency"][scan_key]
        body = replay["request"]["body"]
        body["packages"][0] = dict(reversed(body["packages"][0].items()))
        replay["request"]["body"] = dict(reversed(body.items()))
        self.assertEqual(self.req("POST", "/_test/import", document), (204, None))
        self.reopen()
        self.assertEqual(self.post(scan, 200), scanned)

    def stage3_client(self):
        stage3 = Path(__file__).resolve().parents[2] / "stage-3"
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        env = {**os.environ, "PORT": str(port), "PYTHONPATH": str(stage3),
               "STATE_PATH": str(Path(self.tmp.name) / "stage3.json")}
        proc = subprocess.Popen([sys.executable, "-m", "exposure_service"], cwd=stage3,
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        def stop():
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=5)

        self.addCleanup(stop)

        def old(method, path, body=None, token=None, key=None, raw_response=False):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                headers = {}
                if token is not None:
                    headers["Authorization"] = "Bearer " + token
                if key is not None:
                    headers["Idempotency-Key"] = key
                conn.request(method, path, json.dumps(body) if body is not None else None, headers)
                response = conn.getresponse()
                raw = response.read()
                return response.status, raw if raw_response else (json.loads(raw) if raw else None)
            finally:
                conn.close()

        for _ in range(100):
            try:
                if old("GET", "/health")[0] == 200:
                    break
            except OSError:
                time.sleep(.02)
        else:
            self.fail("Stage 3 service failed readiness")
        self.assertEqual(old("POST", "/_test/reset", config()), (204, None))
        return old
