"""4E1: a genuine Stage 2 -> Stage 3 -> Stage 4 quarter, over HTTP."""

from contextlib import contextmanager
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

from tests.test_foundation import config


ROOT = Path(__file__).resolve().parents[2]
F, D, H = 2, 5, 6               # Stage 2 cutoff, Stage 3 cutoff, initial Stage 4 head
DEP = "/deployments/dep"
VIEWS = ("/exposures", "/summary", DEP)
OLD = {"package": "lib", "version": "1.0.0", "ecosystem": "plain"}
FIXED = {**OLD, "version": "2.0.0"}
APP = {**OLD, "package": "app"}
REQUIRES = [{"package": "lib", "range": {"introduced": "1.0.0", "fixed": None}}]


@contextmanager
def service(stage, state_path):
    """Run the actual stage entry point with a private state file."""
    cwd = ROOT / f"stage-{stage}"
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    env = {**os.environ, "PORT": str(port), "STATE_PATH": str(state_path),
           "PYTHONPATH": str(cwd), "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "exposure_service"], cwd=cwd, env=env)

    def call(method, path, body=None, token=None, key=None):
        headers = {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if key is not None:
            headers["Idempotency-Key"] = key
        raw = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request(method, path, raw, headers)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and proc.poll() is None:
            try:
                if call("GET", "/health")[0] == 200 and proc.poll() is None:
                    break
            except OSError:
                pass
            time.sleep(.02)
        else:
            raise RuntimeError(f"Stage {stage} failed readiness (exit={proc.poll()})")
        yield call
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def scan(day, key, *packages):
    return f"{DEP}/scans", {"day": day, "packages": list(packages)}, "scanner", key


def plan(day, key, slots=0):
    return "/plans", {"day": day, "slots": slots}, "ops", key


def publish(aid, severity):
    return "/advisories", {"advisory_id": aid, "package": "lib", "day": 3,
                           "ranges": [{"introduced": None, "fixed": FIXED["version"]}],
                           "severity": severity, "likelihood": 100}, "feed", f"publish-{aid}"


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def read(self, client, path):
        result = client("GET", path, token="ops")
        self.assertEqual(result[0], 200, (path, result[1][:250]))
        return result

    def raw_export(self, client):
        return self.read(client, "/_test/export")[1]

    def post(self, client, request, status):
        result = client("POST", *request)
        self.assertEqual(result[0], status, (request[0], result[1][:250]))
        return result

    def error(self, result, status, code):
        self.assertEqual((result[0], json.loads(result[1])["error"]["code"]), (status, code))

    def capture(self, client, cases):
        return [(request, self.post(client, request, status)) for request, status in cases]

    def capture_reads(self, client, paths):
        return {path: self.read(client, path) for path in paths}

    def assert_replays(self, client, replays):
        for request, result in replays:
            with self.subTest(replay=request[3]):
                self.assertEqual(client("POST", *request), result)

    def legacy_quarter(self):
        with service(2, self.directory / "stage2.json") as stage2:
            self.assertEqual(stage2("POST", "/_test/reset", config()), (204, b""))
            for item in (OLD, FIXED):
                self.post(stage2, ("/releases", {**item, "day": F}, "feed", item["version"]), 201)
            stage2_export = self.raw_export(stage2)
            self.assertEqual(json.loads(stage2_export)["day"], F)

        with service(3, self.directory / "stage3.json") as stage3:
            self.assertEqual(stage3("POST", "/_test/import", stage2_export), (204, b""))
            self.post(stage3, ("/releases", {**APP, "day": 3, "requires": REQUIRES}, "feed", "app"), 201)
            replays = self.capture(stage3, (
                (publish("RISK", 70), 201),
                (publish("RETIRED", 90), 201),
                (scan(3, "legacy-scan", APP, OLD), 200),
                (scan(4, "legacy-refusal", {**OLD, "version": "9.0.0"}), 409),
                (plan(D, "legacy-plan"), 201),
            ))
            self.error(replays[3][1], 409, "unknown_release")
            publication = json.loads(replays[0][1][1])["advisory"]
            self.assertNotIn("amended_day", publication)
            self.assertNotIn("withdrawn_day", publication)
            reads = self.capture_reads(stage3, (path + query for path in VIEWS for query in ("", "?as_of=3")))
            exported = self.raw_export(stage3)
        return exported, reads, replays

    def assert_floors(self, client, state):
        self.assertEqual((state["history_floor"], state["scan_floor"], state["known_floor"]), (F, D, D))
        for path in VIEWS:
            with self.subTest(route=path):
                self.error(client("GET", f"{path}?as_of={F - 1}", token="ops"), 422, "validation_failed")
        for path in VIEWS[:2]:
            self.error(client("GET", f"{path}?as_of=3&known={D - 1}", token="ops"),
                       422, "validation_failed")
            self.assertEqual(self.read(client, f"{path}?as_of=3&known={D}"),
                             self.read(client, f"{path}?as_of=3"))

    def assert_scan_floor(self, client, key):
        request = scan(D - 1, key, APP, OLD)
        before = json.loads(self.raw_export(client))
        self.assertGreater(before["day"], D)
        self.assertLessEqual(before["day"] - (D - 1), 14)
        return self.record_refusal(client, before, request, "scanner", "stale_time")

    def record_refusal(self, client, before, request, role, code):
        result = self.post(client, request, 409)
        self.error(result, 409, code)
        after = json.loads(self.raw_export(client))
        stored_key = json.dumps([[role, None], request[3]], separators=(",", ":"))
        self.assertNotIn(stored_key, before["idempotency"])
        self.assertEqual(after["idempotency"].pop(stored_key), {
            "request": {"path": request[0], "body": request[1]},
            "response": {"status": result[0], "body": result[1].decode()},
        })
        self.assertEqual(after, before)
        return request, result

    def upgrade(self, client):
        exported, reads, replays = self.legacy_quarter()
        legacy = json.loads(exported)
        self.assertEqual((legacy["format"], legacy["history_floor"], legacy["day"]), (1, F, D))
        self.assertEqual(legacy["releases"]["app@1.0.0"]["requires"], REQUIRES)
        self.assertEqual(set(legacy["exposures"]), {"dep/RISK", "dep/RETIRED"})
        self.assertEqual(set(legacy["plans"]), {str(D)})
        self.assertEqual(client("POST", "/_test/import", exported), (204, b""))
        migrated = json.loads(self.raw_export(client))
        self.assertEqual(migrated["format"], 2)
        self.assertEqual({key: migrated[key] for key in legacy if key != "format"},
                         {key: legacy[key] for key in legacy if key != "format"})
        self.assertEqual(migrated["baseline"], {
            "state": {key: value for key, value in legacy.items() if key not in ("history", "history_floor")},
            "history_count": len(legacy["history"]),
        })
        self.assertEqual(migrated["moments"], [])
        self.assertEqual(migrated.get("acceptances", {}), {})
        for aid in ("RISK", "RETIRED"):
            advisory = json.loads(self.read(client, f"/advisories/{aid}")[1])["advisory"]
            self.assertEqual(advisory, {**legacy["advisories"][aid],
                                        "amended_day": None, "withdrawn_day": None})
        for path, old in reads.items():
            with self.subTest(upgraded_read=path):
                actual, expected = json.loads(self.read(client, path)[1]), json.loads(old[1])
                if path.startswith("/exposures"):
                    self.assertTrue(expected["exposures"])
                    for row in expected["exposures"]:
                        row["accepted_until"] = None
                self.assertEqual(actual, expected)
        return migrated, replays

    def exposures(self, client, query=""):
        return {row["advisory_id"]: row for row in json.loads(
            self.read(client, "/exposures" + query)[1])["exposures"]}

    def assert_read_only(self, client, path, reads, replays):
        raw, disk = self.raw_export(client), path.read_bytes()
        self.assert_floors(client, json.loads(raw))
        for route, expected in reads.items():
            with self.subTest(read=route):
                self.assertEqual(self.read(client, route), expected)
        self.assert_replays(client, replays)
        self.assertEqual(self.raw_export(client), raw)
        self.assertEqual(path.read_bytes(), disk)

    def extend_quarter(self, source):
        amend = ("/advisories/RISK/amendments", {"day": 7, "severity": 90}, "feed", "amend")
        withdraw = ("/advisories/RETIRED/withdrawal", {"day": 8}, "feed", "withdraw")
        flag = ("/advisories/RISK/exploited", {"day": 10, "since": 8}, "feed", "flag")
        replays = self.capture(source, ((amend, 200), (withdraw, 200), (flag, 200)))

        prior = self.exposures(source, "?as_of=6")["RISK"]
        amended = self.exposures(source, "?as_of=7")["RISK"]
        self.assertEqual((prior["opened_day"], prior["fix_by"]), (3, 33))
        self.assertEqual((amended["opened_day"], amended["fix_by"]), (3, 10))
        self.assertIn("RETIRED", self.exposures(source, "?as_of=7"))
        self.assertNotIn("RETIRED", self.exposures(source, "?as_of=8"))
        self.assertFalse(amended["exploited"])
        self.assertTrue(self.exposures(source, "?as_of=8")["RISK"]["exploited"])
        self.assertFalse(self.exposures(source, "?as_of=8&known=9")["RISK"]["exploited"])

        # Accept the day-9 fix after a day-11 scan. The known=10 prefix
        # ends before the day-11 scan and therefore excludes the late fix.
        head_scan = scan(11, "head-scan", APP, OLD)
        replays.extend(self.capture(source, ((head_scan, 200),)))
        historical = tuple(f"{route}?as_of=9" for route in VIEWS[:2])
        earlier = self.capture_reads(source, historical)
        self.assertEqual(set(self.exposures(source, "?as_of=9")), {"RISK"})
        self.assertEqual(json.loads(earlier["/summary?as_of=9"][1])["risk"], 4500)
        late_scan = scan(9, "late-fix", APP, FIXED)
        replays.extend(self.capture(source, ((late_scan, 200),)))
        for route, previous in earlier.items():
            with self.subTest(rewritten=route):
                self.assertNotEqual(self.read(source, route), previous)
                self.assertEqual(self.read(source, f"{route}&known=10"), previous)
        self.assertEqual(self.exposures(source, "?as_of=9"), {})
        self.assertEqual(json.loads(self.read(source, "/summary?as_of=9")[1]),
                         {"day": 9, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})

        accept = ("/acceptances", {"deployment_id": "dep", "advisory_id": "RISK", "day": 12, "until": 13},
                  "team-a", "accept")
        replays.extend(self.capture(source, ((accept, 201), (plan(13, "native-plan", slots=1), 201))))
        self.assertEqual(json.loads(replays[-1][1][1])["plan"]["upgrades"], [])
        self.assertIsNone(self.exposures(source, "?as_of=11")["RISK"]["accepted_until"])
        current = self.exposures(source)["RISK"]
        self.assertEqual((current["opened_day"], current["accepted_until"]), (11, 13))
        self.assertEqual(json.loads(self.read(source, "/summary")[1])["risk"], 0)
        state = json.loads(self.raw_export(source))
        self.assertEqual([m["day"] for m in state["moments"][-4:]], [11, 9, 12, 13])
        self.assertEqual(state["acceptances"], {
            "dep/RISK": [{"deployment_id": "dep", "advisory_id": "RISK", "from": 12, "until": 13}],
        })
        replays.append(self.record_refusal(source, state, (
            "/advisories/RETIRED/amendments", {"day": 13, "severity": 70}, "feed", "refuse-withdrawn",
        ), "feed", "withdrawn"))
        return replays

    def assert_invalid_transfer_is_atomic(self, client, path, transfer):
        raw, disk = self.raw_export(client), path.read_bytes()
        bad = json.loads(transfer)
        interval = bad["acceptances"]["dep/RISK"][0]
        # Still a well-formed interval, but no longer the accepted moment's interval.
        interval["until"] = interval["from"]
        self.error(client("POST", "/_test/import", bad), 422, "validation_failed")
        self.assertEqual(self.raw_export(client), raw)
        self.assertEqual(path.read_bytes(), disk)

    def continue_quarter(self, client):
        history = tuple(f"{route}?as_of=10" for route in VIEWS[:2])
        before = self.capture_reads(client, history)
        self.assertEqual(self.exposures(client, "?as_of=10"), {})
        self.assertEqual(json.loads(before["/summary?as_of=10"][1])["open_exposures"], 0)

        late = scan(10, "continuation-scan", APP, OLD)
        advice = plan(14, "continuation-plan", slots=1)
        replays = self.capture(client, ((late, 200), (advice, 201)))
        self.assertEqual(json.loads(replays[0][1][1])["deployment"]["last_scan_day"], 11)
        row = self.exposures(client, "?as_of=10")["RISK"]
        self.assertEqual((row["opened_day"], row["fix_by"], row["exploited"]), (10, 17, True))
        self.assertEqual(json.loads(self.read(client, "/summary?as_of=10")[1]),
                         {"day": 10, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 4500})
        for route, expected in before.items():
            self.assertNotEqual(self.read(client, route), expected)
            self.assertEqual(self.read(client, f"{route}&known=12"), expected)

        # Day 14 is an eligible window, and coverage ended at day 13.
        # The plan advises a fix but must not change what's installed.
        self.assertEqual(json.loads(replays[1][1][1]), {"plan": {
            "day": 14, "slots": 1, "upgrades": [{"deployment_id": "dep", **FIXED}],
        }})
        current = self.exposures(client)["RISK"]
        self.assertEqual((current["version"], current["accepted_until"]), (OLD["version"], None))
        state = json.loads(self.raw_export(client))
        self.assertEqual(state["day"], 14)
        self.assertEqual([m["day"] for m in state["moments"][-2:]], [10, 14])
        return replays, state

    def test_quarter_transfer(self):
        source_path = self.directory / "source.json"
        with service(4, source_path) as source:
            migrated, replays = self.upgrade(source)
            self.post(source, ("/releases", {**OLD, "package": "clock", "day": H}, "feed", "advance"), 201)
            replays.append(self.assert_scan_floor(source, "floor-at-head"))
            self.post(source, scan(D, "floor-inclusive", APP, OLD), 200)
            state = json.loads(self.raw_export(source))
            self.assertEqual(state["day"], H)
            self.assertEqual(state["scans"]["dep"]["last_scan_day"], D)
            self.assertEqual(state["history"][:len(migrated["history"])], migrated["history"])
            self.assertEqual(state["baseline"], migrated["baseline"])
            self.assert_read_only(source, source_path, {}, replays)

            replays.extend(self.extend_quarter(source))
            paths = (*VIEWS, "/advisories/RISK", "/advisories/RETIRED", f"{DEP}?as_of=9",
                     *(path + query for path in VIEWS[:2] for query in (
                         "?as_of=7", "?as_of=8", "?as_of=9", "?as_of=9&known=10",
                         "?as_of=10", "?as_of=10&known=12")))
            reads = self.capture_reads(source, paths)
            combined = json.loads(self.raw_export(source))
            self.assertEqual(combined["history"][:len(migrated["history"])], migrated["history"])
            self.assertEqual(combined["baseline"], migrated["baseline"])

        recipient_path = self.directory / "recipient.json"
        with service(4, source_path) as source:
            self.assertEqual(json.loads(self.raw_export(source)), combined)
            self.assert_read_only(source, source_path, reads, replays)
            replays.append(self.assert_scan_floor(source, "floor-after-source-reopen"))
            transfer = self.raw_export(source)
            document = json.loads(transfer)

            with service(4, recipient_path) as recipient:
                self.assertEqual(recipient("POST", "/_test/reset", config()), (204, b""))
                self.assertEqual(recipient("POST", "/_test/import", transfer), (204, b""))
                self.assertEqual(json.loads(self.raw_export(recipient)), document)
                self.assert_read_only(recipient, recipient_path, reads, replays)

            with service(4, recipient_path) as recipient:
                self.assertEqual(json.loads(self.raw_export(recipient)), document)
                self.assert_read_only(recipient, recipient_path, reads, replays)

                # The same fresh floor probe on both stores keeps the starting
                # states identical for continuation, including the new refusal.
                refusal = self.assert_scan_floor(recipient, "floor-after-transfer")
                self.assertEqual(self.assert_scan_floor(source, "floor-after-transfer"), refusal)
                replays.append(refusal)
                self.assert_invalid_transfer_is_atomic(recipient, recipient_path, transfer)
                self.assertEqual(json.loads(self.raw_export(recipient)), json.loads(self.raw_export(source)))

                source_new, source_state = self.continue_quarter(source)
                recipient_new, recipient_state = self.continue_quarter(recipient)
                self.assertEqual(recipient_new, source_new)
                self.assertEqual(recipient_state, source_state)
                updated_reads = self.capture_reads(source, paths)
                self.assert_read_only(source, source_path, updated_reads, replays + source_new)
                self.assert_read_only(recipient, recipient_path, updated_reads, replays + source_new)
