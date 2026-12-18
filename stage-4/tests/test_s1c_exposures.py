import copy
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from exposure_service.store import Store
from tests.test_foundation import config
from tests import test_s1b_mutations as mutation_tests


class ExposureTests(unittest.TestCase):
    setUp = mutation_tests.MutationTests.setUp
    tearDown = mutation_tests.MutationTests.tearDown
    req = mutation_tests.MutationTests.req

    def release(self, ver="2.0.0", day=0, pkg="pkg"):
        self.assertEqual(self.req("POST", "/releases", {
            "package": pkg, "version": ver, "day": day}, "feed")[0], 201)

    def publish(self, aid="ADV", severity=90, day=0, ranges=None, pkg="pkg"):
        body = {"advisory_id": aid, "package": pkg, "severity": severity,
                "likelihood": 999, "day": day,
                "ranges": ranges if ranges is not None else [{"introduced": None, "fixed": "10.0.0"}]}
        status, result = self.req("POST", "/advisories", body, "feed")
        self.assertEqual(status, 201)
        return result["advisory"]

    def scan(self, ver="2.0.0", day=0, did="dep"):
        body = {"day": day, "packages": [] if ver is None else [{"package": "pkg", "version": ver}]}
        status, result = self.req("POST", f"/deployments/{did}/scans", body, "scanner")
        self.assertEqual(status, 200)
        return result["deployment"]

    def exposures(self, query="", token="ops"):
        status, result = self.req("GET", "/exposures" + query, token=token)
        self.assertEqual(status, 200)
        return result

    def summary(self):
        status, result = self.req("GET", "/summary", token="ops")
        self.assertEqual(status, 200)
        return result

    def test_scan_publication_numeric_ranges_close_reopen_and_continuity(self):
        for ver in ["1.0.0", "2.0.0", "3.0.0", "9.999999999.0", "10.0.0", "11.0.0"]:
            self.release(ver)
        ranges = [{"introduced": "2.0.0", "fixed": "10.0.0"},
                  {"introduced": "3.0.0", "fixed": "10.0.0"},
                  {"introduced": "11.0.0", "fixed": None}]
        self.publish(ranges=ranges)
        self.scan("1.0.0", day=1)
        self.assertEqual(self.exposures(), {"exposures": [], "has_more": False})
        self.scan(day=2)
        expected = {"deployment_id": "dep", "advisory_id": "ADV", "package": "pkg",
                    "version": "2.0.0", "ecosystem": "plain", "opened_day": 2, "fix_by": 9,
                    "via": ["pkg"], "exploited": False, "overdue": False, "accepted_until": None}
        self.assertEqual(self.exposures(), {"exposures": [expected], "has_more": False})
        for day, ver in [(3, "3.0.0"), (4, "9.999999999.0"), (5, "11.0.0")]:
            self.scan(ver, day=day)
            expected["version"] = ver
            self.assertEqual(self.exposures()["exposures"], [expected])
        self.scan("10.0.0", day=6)  # Fixed endpoint is exclusive.
        self.assertEqual(self.exposures()["exposures"], [])
        self.scan(day=7)
        expected.update(version="2.0.0", opened_day=7, fix_by=14)
        self.assertEqual(self.exposures()["exposures"], [expected])
        self.scan(None, day=8)
        self.assertEqual(self.exposures()["exposures"], [])
        self.scan(day=9)
        self.publish("LATE", severity=39, day=10)
        results = self.exposures()["exposures"]
        self.assertEqual([(e["advisory_id"], e["opened_day"], e["fix_by"]) for e in results],
                         [("ADV", 9, 16), ("LATE", 10, 190)])
        self.publish("EMPTY", day=10, ranges=[{"introduced": None, "fixed": "0.0.0"}])
        self.assertEqual(len(self.exposures()["exposures"]), 2)

    def test_all_deadline_bands_exploitation_and_accepted_day_only(self):
        self.release()
        self.scan()
        for severity, days in [(0, 180), (39, 180), (40, 90), (69, 90), (70, 30), (89, 30), (90, 7), (100, 7)]:
            self.publish(str(severity), severity, day=1)
            e = next(e for e in self.exposures()["exposures"] if e["advisory_id"] == str(severity))
            self.assertEqual((e["opened_day"], e["fix_by"]), (1, 1 + days))
        self.assertEqual(self.req("POST", "/advisories/90/exploited", {"day": 2}, "feed")[0], 200)
        before = self.exposures()["exposures"]
        self.assertEqual([e["advisory_id"] for e in before if e["exploited"]], ["90"])
        self.release(day=8, pkg="unrelated")
        self.assertFalse(any(e["overdue"] for e in self.exposures()["exposures"]))
        refusal_body = {"day": 999, "packages": [{"package": "absent", "version": "1.0.0"}]}
        refusal = self.req("POST", "/deployments/dep/scans", refusal_body, "scanner", "refusal", True)
        self.assertEqual(refusal[0], 409)
        self.assertEqual(self.summary()["day"], 8)
        self.assertFalse(any(e["overdue"] for e in self.exposures()["exposures"]))
        self.assertEqual(self.req("POST", "/tokens", {"role": "feed", "token": "feed2", "day": 9}, "ops")[0], 200)
        self.assertEqual([e["advisory_id"] for e in self.exposures()["exposures"] if e["overdue"]], ["100", "90"])
        self.assertEqual(self.req("POST", "/deployments/dep/scans", refusal_body, "scanner", "refusal", True), refusal)
        self.assertEqual(self.summary()["day"], 9)
        after = self.exposures()["exposures"]
        self.assertEqual([(e["opened_day"], e["fix_by"]) for e in after],
                         [(e["opened_day"], e["fix_by"]) for e in before])

    def test_changes_validation_precedence_and_preserved_scan_deadlines(self):
        self.release()
        self.publish()
        self.scan(day=1)
        before = self.exposures()["exposures"]
        body = {"day": 2, "criticality": 2, "windows": [1, 3]}
        original = self.req("POST", "/deployments/dep/changes", body, "ops", "change", True)
        expected = {**config()["deployments"][0], "criticality": 2, "windows": [1, 3],
                    "packages": [{"package": "pkg", "version": "2.0.0", "ecosystem": "plain"}], "last_scan_day": 1}
        self.assertEqual(original, (200, json.dumps({"deployment": expected}, separators=(",", ":")).encode()))
        self.assertEqual(self.store.state["changes"], {"dep": [body]})
        self.assertEqual(self.exposures()["exposures"], before)
        self.assertEqual(self.summary()["risk"], 180)
        self.assertEqual(self.req("GET", "/deployments/dep", token="team-a"), (200, {"deployment": expected}))
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {"day": 3, "criticality": 1}, "ops")[0], 200)
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {"day": 3, "windows": [6]}, "ops")[0], 200)
        snapshot = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        self.assertEqual(self.req("POST", "/deployments/dep/changes", body, "ops", "change", True), original)
        for bad in [None, [], {}, {"day": 3}, {"criticality": 2}, {"day": True, "criticality": 2},
                    {"day": -1, "criticality": 2}, {"day": 3.0, "criticality": 2},
                    {"day": 3, "criticality": 0}, {"day": 3, "criticality": 6},
                    {"day": 3, "criticality": True}, {"day": 3, "criticality": 1.0},
                    {"day": 3, "criticality": None}, {"day": 3, "windows": []},
                    {"day": 3, "windows": [0, 0]}, {"day": 3, "windows": [7]},
                    {"day": 3, "windows": [True]}, {"day": 3, "windows": [1.0]},
                    {"day": 3, "windows": None}, {"day": 3, "criticality": 2, "extra": 1}]:
            with self.subTest(body=bad):
                self.assertEqual(self.req("POST", "/deployments/dep/changes", bad, "ops", "change")[0], 422)
        for key in [None, "", "x" * 201]:
            self.assertEqual(self.req("POST", "/deployments/dep/changes", body, "ops", key)[0], 422)
        for token, status in [(None, 401), ("bad", 401), ("scanner", 403), ("team-a", 403), ("ops", 404)]:
            self.assertEqual(self.req("POST", "/deployments/missing/changes", {}, token, None)[0], status)
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {**body, "day": 0}, "ops", "change")[1]["error"]["code"], "idempotency_key_reuse")
        self.assertEqual(self.store.state, snapshot)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.req("POST", "/deployments/dep/changes", body, "ops")[1]["error"]["code"], "stale_time")
        self.assertEqual(self.store.state["changes"], snapshot["changes"])
        self.assertEqual(self.store.state["day"], 3)
        self.assertEqual(Store(self.store.path).state, self.store.state)

    def test_resource_reads_exact_objects_permissions_and_no_writes(self):
        expected = {**config()["deployments"][0], "packages": [], "last_scan_day": None}
        self.assertEqual(self.req("GET", "/deployments/dep", token="ops"), (200, {"deployment": expected}))
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {"day": 0, "windows": [2]}, "ops"),
                         (200, {"deployment": {**expected, "windows": [2]}}))
        for pkg in ["z", "a"]:
            self.release(pkg=pkg)
        packages = [{"package": p, "version": "2.0.0", "ecosystem": "plain"} for p in ["z", "a"]]
        self.assertEqual(self.req("POST", "/deployments/dep/scans", {"day": 1, "packages": packages}, "scanner")[0], 200)
        expected.update(windows=[2], packages=list(reversed(packages)), last_scan_day=1)
        advisory = self.publish(day=1)
        self.assertEqual(self.req("GET", "/advisories/ADV", token="ops"), (200, {"advisory": advisory}))
        self.assertEqual(self.req("POST", "/advisories/ADV/exploited", {"day": 2}, "feed")[0], 200)
        advisory["exploited_day"] = 2
        snapshot, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        for token in ["team-a", "ops"]:
            self.assertEqual(self.req("GET", "/deployments/dep", token=token), (200, {"deployment": expected}))
        self.assertEqual(self.req("GET", "/advisories/ADV", token="ops"), (200, {"advisory": advisory}))
        for route in ["/advisories/ADV", "/deployments/dep", "/exposures", "/summary"]:
            for token in [None, "bad"]:
                self.assertEqual(self.req("GET", route, token=token)[0], 401)
            for token in ["feed", "scanner"]:
                self.assertEqual(self.req("GET", route, token=token)[0], 403)
        for route in ["/advisories/ADV", "/advisories/missing", "/summary"]:
            self.assertEqual(self.req("GET", route, token="team-a")[0], 403)
        for route, token in [("/advisories/missing", "ops"), ("/deployments/missing", "ops"),
                             ("/deployments/dep", "team-b"), ("/deployments/missing", "team-a")]:
            self.assertEqual(self.req("GET", route, token=token)[0], 404)
        self.exposures()
        self.summary()
        self.assertEqual(self.store.state, snapshot)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_listing_pagination_filtering_and_malformed_queries(self):
        cfg = config()
        cfg["deployments"] += [
            {"deployment_id": "dep-2", "team_id": "alpha", "criticality": 1, "windows": [0]},
            {"deployment_id": "dep.3", "team_id": "beta", "criticality": 2, "windows": [0]}]
        self.assertEqual(self.req("POST", "/_test/reset", cfg)[0], 204)
        self.release()
        for did in ["dep.3", "dep-2", "dep"]:
            self.scan(did=did)
        for aid in ["B", "A"]:
            self.publish(aid)
        pairs = [(d, a) for d in ["dep", "dep-2", "dep.3"] for a in ["A", "B"]]
        def ids(result):
            return [(e["deployment_id"], e["advisory_id"]) for e in result["exposures"]]
        first = self.exposures("?limit=2")
        self.assertEqual(ids(first), pairs[:2]); self.assertTrue(first["has_more"])
        second = self.exposures("?limit=2&after=dep/B")
        self.assertEqual(ids(second), pairs[2:4]); self.assertTrue(second["has_more"])
        last = self.exposures("?limit=2&after=dep-2/B")
        self.assertEqual(ids(last), pairs[4:]); self.assertFalse(last["has_more"])
        self.assertEqual(self.exposures("?after=dep.3/B"), {"exposures": [], "has_more": False})
        self.assertEqual(ids(self.exposures("?after=dep/AA&limit=1")), [("dep", "B")])
        self.assertEqual(ids(self.exposures("?after=dep-/missing")), pairs[2:])
        self.assertEqual(ids(self.exposures("?limit=500")), pairs)
        filtered = self.exposures("?deployment_id=dep-2&limit=2")
        self.assertEqual(ids(filtered), pairs[2:4]); self.assertFalse(filtered["has_more"])
        self.assertTrue(self.exposures("?deployment_id=dep-2&limit=1")["has_more"])
        own = self.exposures("?limit=4", "team-a")
        self.assertEqual(ids(own), pairs[:4]); self.assertFalse(own["has_more"])
        self.assertEqual(ids(self.exposures(token="team-b")), pairs[4:])
        for query, token in [("deployment_id=missing", "ops"), ("deployment_id=dep.3", "team-a")]:
            self.assertEqual(self.req("GET", "/exposures?" + query, token=token)[0], 404)
        for query in ["limit=", "limit=-1", "limit=0", "limit=501", "limit=1.0", "limit=true",
                      "limit=%201", "limit=1000000000000000", "after=", "after=a", "after=/b",
                      "after=a/", "after=a/b/c", "after=a/%20", "after=" + "a" * 65 + "/b",
                      "unknown=1", "limit=1&limit=2", "after=a/b&after=a/b",
                      "deployment_id=dep&deployment_id=dep"]:
            with self.subTest(query=query):
                self.assertEqual(self.req("GET", "/exposures?" + query, token="ops")[0], 422)
        self.scan(None, did="dep-2")
        self.assertEqual(self.exposures("?deployment_id=dep-2"), {"exposures": [], "has_more": False})

    def test_default_limit_is_100_and_page_boundary(self):
        self.release()
        self.scan()
        for i in range(101):
            self.publish(f"A{i:03}")
        first = self.exposures()
        self.assertEqual(len(first["exposures"]), 100)
        self.assertEqual(first["exposures"][-1]["advisory_id"], "A099")
        self.assertTrue(first["has_more"])
        last = self.exposures("?after=dep/A099")
        self.assertEqual([e["advisory_id"] for e in last["exposures"]], ["A100"])
        self.assertFalse(last["has_more"])

    def test_summary_combined_multipliers_changes_and_closed_exposures(self):
        self.assertEqual(self.summary(), {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        cfg = config()
        cfg["deployments"].append({"deployment_id": "other", "team_id": "beta", "criticality": 2, "windows": [1]})
        self.assertEqual(self.req("POST", "/_test/reset", cfg)[0], 204)
        self.release()
        self.publish("HIGH", 90)
        self.publish("LOW", 39)
        for did in ["dep", "other"]:
            self.scan(did=did)
        self.assertEqual(self.summary(), {"day": 0, "open_exposures": 4, "overdue": 0, "exploited_open": 0, "risk": 903})
        self.assertEqual(self.req("POST", "/advisories/HIGH/exploited", {"day": 7}, "feed")[0], 200)
        self.assertEqual(self.summary(), {"day": 7, "open_exposures": 4, "overdue": 0, "exploited_open": 2, "risk": 6573})
        self.release(day=8, pkg="clock")
        self.assertEqual(self.summary(), {"day": 8, "open_exposures": 4, "overdue": 2, "exploited_open": 2, "risk": 31773})
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {"day": 8, "criticality": 1}, "ops")[0], 200)
        self.assertEqual(self.summary()["risk"], 13617)
        self.scan(None, 8, "other")
        self.assertEqual(self.summary(), {"day": 8, "open_exposures": 2, "overdue": 1, "exploited_open": 1, "risk": 4539})
        self.scan(None, 9)
        self.assertEqual(self.summary(), {"day": 9, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})

    def test_atomic_lifecycle_and_change_failure_and_replay(self):
        self.release()
        self.scan(day=1)
        publication = {"advisory_id": "ADV", "package": "pkg", "ranges": [{"introduced": None, "fixed": None}],
                       "severity": 90, "likelihood": 0, "day": 2}
        attempts = [("/advisories", publication, "feed", "publish", 201),
                    ("/deployments/dep/changes", {"day": 3, "criticality": 2}, "ops", "change", 200),
                    ("/deployments/dep/scans", {"day": 4, "packages": []}, "scanner", "close", 200),
                    ("/deployments/dep/scans", {"day": 5, "packages": [{"package": "pkg", "version": "2.0.0", "ecosystem": "plain"}]}, "scanner", "reopen", 200)]
        responses = []
        for route, body, token, key, status in attempts:
            snapshot, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
            with patch("exposure_service.store.os.replace", side_effect=OSError("injected before replacement")):
                self.assertEqual(self.req("POST", route, body, token, key)[0], 500)
            self.assertEqual(self.store.state, snapshot)
            self.assertEqual(self.store.path.read_bytes(), disk)
            self.assertEqual(list(self.store.path.parent.iterdir()), [self.store.path])
            response = self.req("POST", route, body, token, key, True)
            self.assertEqual(response[0], status)
            responses.append(response)
            self.assertEqual(Store(self.store.path).state, self.store.state)
        e = self.exposures()["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"]), (5, 12))
        refusal_body = {"day": 20, "packages": [{"package": "pkg", "version": "9.0.0"}]}
        before = copy.deepcopy(self.store.state)
        refusal = self.req("POST", "/deployments/dep/scans", refusal_body, "scanner", "refusal", True)
        self.assertEqual(refusal[0], 409)
        self.assertEqual({k: v for k, v in self.store.state.items() if k != "idempotency"},
                         {k: v for k, v in before.items() if k != "idempotency"})
        self.release("9.0.0", day=20)
        snapshot, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        for (route, body, token, key, _), response in zip(attempts, responses):
            self.assertEqual(self.req("POST", route, body, token, key, True), response)
        self.assertEqual(self.req("POST", "/deployments/dep/scans", refusal_body, "scanner", "refusal", True), refusal)
        self.assertEqual(self.store.state, snapshot)
        self.assertEqual(self.store.path.read_bytes(), disk)


class ExposureKillTests(unittest.TestCase):
    def test_exposures_changes_reads_summary_and_retries_survive_sigkill(self):
        with tempfile.TemporaryDirectory() as directory:
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            path = Path(directory) / "state.json"
            env = {**os.environ, "PORT": str(port), "STATE_PATH": str(path)}

            def request(route, body=None, token="ops", key=None, method="POST"):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                headers = {"Authorization": "Bearer " + token}
                if key is not None:
                    headers["Idempotency-Key"] = key
                conn.request(method, route, body=None if body is None else json.dumps(body), headers=headers)
                response = conn.getresponse()
                result = response.status, response.read()
                conn.close()
                return result

            def stop(process):
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=3)

            def start():
                process = subprocess.Popen([sys.executable, "-m", "exposure_service"], env=env,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.addCleanup(stop, process)
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        self.fail(str(process.communicate()))
                    try:
                        if request("/health", method="GET")[0] == 200:
                            return process
                    except OSError:
                        time.sleep(.02)
                self.fail("server did not become ready")

            process = start()
            self.assertEqual(request("/_test/reset", config())[0], 204)
            mutations = [
                ("/releases", {"package": "pkg", "version": "2.0.0", "day": 0}, "feed", "release", 201),
                ("/advisories", {"advisory_id": "ADV", "package": "pkg", "ranges": [{"introduced": None, "fixed": None}], "severity": 90, "likelihood": 0, "day": 0}, "feed", "publish", 201),
                ("/deployments/dep/scans", {"day": 1, "packages": [{"package": "pkg", "version": "2.0.0", "ecosystem": "plain"}]}, "scanner", "open", 200),
                ("/deployments/dep/scans", {"day": 2, "packages": []}, "scanner", "close", 200),
                ("/deployments/dep/scans", {"day": 3, "packages": [{"package": "pkg", "version": "2.0.0", "ecosystem": "plain"}]}, "scanner", "reopen", 200),
                ("/deployments/dep/changes", {"day": 4, "criticality": 2, "windows": [4]}, "ops", "change", 200),
                ("/advisories/ADV/exploited", {"day": 11}, "feed", "flag", 200),
                ("/deployments/dep/changes", {"day": 5, "criticality": 1}, "ops", "stale", 409)]
            responses = []
            for route, body, token, key, status in mutations:
                response = request(route, body, token, key)
                self.assertEqual(response[0], status)
                responses.append(response)
            routes = ["/deployments/dep", "/advisories/ADV", "/exposures", "/summary"]
            reads = [request(route, method="GET") for route in routes]
            self.assertTrue(all(status == 200 for status, _ in reads))
            exposure = json.loads(reads[2][1])["exposures"][0]
            self.assertEqual((exposure["opened_day"], exposure["fix_by"]), (3, 10))
            self.assertEqual(json.loads(reads[3][1]), {"day": 11, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 9000})
            stop(process)
            self.assertEqual(process.returncode, -9)
            disk = path.read_bytes()
            self.assertEqual(json.loads(disk)["changes"], {"dep": [{"day": 4, "criticality": 2, "windows": [4]}]})
            restarted = start()
            self.assertEqual([request(route, method="GET") for route in routes], reads)
            for (route, body, token, key, _), response in zip(mutations, responses):
                self.assertEqual(request(route, body, token, key), response)
            self.assertEqual(request("/deployments/dep", token="team-a", method="GET"), reads[0])
            self.assertEqual(request("/deployments/dep", token="team-b", method="GET")[0], 404)
            self.assertEqual(path.read_bytes(), disk)
            stop(restarted)
