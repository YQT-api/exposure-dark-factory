import concurrent.futures
import copy
import http.client
import json
from pathlib import Path
import random
import socket
import subprocess
import sys
import tempfile
import os
import time
import unittest
from unittest.mock import patch

from exposure_service.exposures import affected, reconcile
from exposure_service.planning import select_upgrades
from exposure_service.store import Store, initial_state
from tests.test_foundation import config
from tests import test_s1b_mutations as mutation_tests


def fixture(deployments=None):
    cfg = config()
    if deployments is not None:
        cfg["deployments"] = deployments
    return initial_state(cfg)


def deployment(did="dep", criticality=5, windows=None):
    return {"deployment_id": did, "team_id": "alpha", "criticality": criticality,
            "windows": list(range(7)) if windows is None else windows}


def release(state, pkg, ver, day=0):
    state["releases"][pkg + "@" + ver] = {"package": pkg, "version": ver, "day": day}


def advisory(state, aid, pkg="pkg", severity=90, likelihood=0, fixed="2.0.0", ranges=None):
    state["advisories"][aid] = {"advisory_id": aid, "package": pkg,
        "ranges": [{"introduced": None, "fixed": fixed}] if ranges is None else ranges,
        "severity": severity, "likelihood": likelihood, "published_day": 0, "exploited_day": None}


def scan(state, did="dep", packages=None, day=0):
    state["scans"][did] = {"packages": packages if packages is not None else [
        {"package": "pkg", "version": "1.0.0"}], "last_scan_day": day}
    reconcile(state, day, deployment_id=did)


class SelectionTests(unittest.TestCase):
    def test_targets_close_all_exposures_and_avoid_newest_advisory_trap(self):
        state = fixture([deployment()])
        for ver in ["1.0.0", "2.0.0", "3.0.0", "10.0.0"]:
            release(state, "pkg", ver)
        advisory(state, "A", fixed="2.0.0")
        advisory(state, "B", fixed="3.0.0")
        advisory(state, "C", ranges=[{"introduced": "10.0.0", "fixed": None}])
        scan(state)
        before = copy.deepcopy(state)
        self.assertEqual(select_upgrades(state, 0, 1), [
            {"deployment_id": "dep", "package": "pkg", "version": "3.0.0", "ecosystem": "plain"}])
        self.assertEqual(state, before)
        # Equal benefit versions use ascending numeric order, never lexical order.
        del state["advisories"]["C"]
        del state["releases"]["pkg@3.0.0"]
        release(state, "pkg", "9.0.0")
        self.assertEqual(select_upgrades(state, 0, 1)[0]["version"], "9.0.0")

    def test_new_exposure_penalty_and_hard_fill_even_when_net_benefit_negative(self):
        state = fixture([deployment()])
        for ver in ["1.0.0", "2.0.0", "3.0.0"]:
            release(state, "pkg", ver)
        advisory(state, "open", severity=1, fixed="2.0.0")
        advisory(state, "trap", severity=100, ranges=[{"introduced": "2.0.0", "fixed": "3.0.0"}])
        scan(state)
        self.assertEqual(select_upgrades(state, 0, 1)[0]["version"], "3.0.0")
        del state["releases"]["pkg@3.0.0"]
        self.assertEqual(select_upgrades(state, 0, 1)[0]["version"], "2.0.0")
        # Severity zero is still an open exposure and must fill a slot.
        state["advisories"]["open"]["severity"] = 0
        self.assertEqual(len(select_upgrades(state, 0, 1)), 1)

    def test_priority_uses_aggregate_risk_likelihood_deadline_exploitation_and_windows(self):
        def pair():
            state = fixture([deployment("a", 1), deployment("z", 1)])
            for pkg in ["pa", "pz"]:
                for ver in ["1.0.0", "2.0.0"]:
                    release(state, pkg, ver)
                advisory(state, pkg, pkg=pkg, severity=50)
            scan(state, "a", [{"package": "pa", "version": "1.0.0"}])
            scan(state, "z", [{"package": "pz", "version": "1.0.0"}])
            return state

        cases = ["tie", "severity", "criticality", "likelihood", "exploited",
                 "overdue", "fix-by proximity", "next window", "aggregate"]
        for factor in cases:
            with self.subTest(factor=factor):
                state = pair()
                day = 0
                if factor == "severity": state["advisories"]["pz"]["severity"] = 51
                if factor == "criticality": state["config"]["deployments"][1]["criticality"] = 2
                if factor == "likelihood": state["advisories"]["pz"]["likelihood"] = 1
                if factor == "exploited": state["advisories"]["pz"]["exploited_day"] = 0
                if factor == "overdue":
                    day = 2
                    state["exposures"]["z/pz"]["fix_by"] = 1
                if factor == "fix-by proximity":
                    state["config"]["deployments"][1]["windows"] = [0, 2]
                    state["exposures"]["z/pz"]["fix_by"] = 0
                    state["advisories"]["pa"]["severity"] = 100
                if factor == "next window":
                    state["config"]["deployments"][1]["windows"] = [0]
                    state["advisories"]["pa"]["severity"] = 100
                if factor == "aggregate":
                    advisory(state, "second", pkg="pz", severity=40)
                    state["advisories"]["pa"]["severity"] = 80
                    reconcile(state, 0)
                self.assertEqual(select_upgrades(state, day, 1)[0]["deployment_id"],
                                 "a" if factor == "tie" else "z")

    def test_rules_fill_slots_and_determinism_over_randomized_states(self):
        rng = random.Random(1923)
        for trial in range(30):
            deps = [deployment(str(i), rng.randint(1, 5), rng.sample(range(7), rng.randint(1, 7)))
                    for i in range(5)]
            state = fixture(deps)
            for pkg in ["a", "b", "z"]:
                for ver in ["0.0.0", "1.0.0", "2.0.0", "10.0.0"]:
                    release(state, pkg, ver)
                # Multiple/disjoint/overlapping ranges and unfixable exposures.
                for j in range(3):
                    advisory(state, pkg + str(j), pkg, rng.randrange(101), rng.randrange(1001),
                             ranges=[{"introduced": None, "fixed": rng.choice(["2.0.0", "10.0.0", None])},
                                     {"introduced": "10.0.0", "fixed": None}])
            for dep in deps:
                scan(state, dep["deployment_id"], [{"package": p, "version": rng.choice(["0.0.0", "1.0.0", "2.0.0"])}
                                                   for p in rng.sample(["a", "b", "z"], rng.randrange(4))])
            day, slots = rng.randrange(14), rng.randrange(17)
            available = set()
            for dep in deps:
                did = dep["deployment_id"]
                if day % 7 not in dep["windows"]: continue
                for item in state["scans"][did]["packages"]:
                    for rel in state["releases"].values():
                        # Independent numeric version comparison for this oracle.
                        if rel["package"] != item["package"] or tuple(map(int, rel["version"].split("."))) <= tuple(map(int, item["version"].split("."))): continue
                        if any(e["deployment_id"] == did and state["advisories"][e["advisory_id"]]["package"] == item["package"]
                               and not affected(state["advisories"][e["advisory_id"]], rel["version"])
                               for e in state["exposures"].values()):
                            available.add((did, item["package"]))
            before = copy.deepcopy(state)
            upgrades = select_upgrades(state, day, slots)
            self.assertEqual(len(upgrades), min(slots, len(available)))
            pairs = [(u["deployment_id"], u["package"]) for u in upgrades]
            self.assertEqual(pairs, sorted(set(pairs)))
            self.assertTrue(set(pairs) <= available)
            for upgrade in upgrades:
                did, pkg, ver = upgrade["deployment_id"], upgrade["package"], upgrade["version"]
                self.assertIn(pkg + "@" + ver, state["releases"])
                self.assertTrue(any(e["deployment_id"] == did and state["advisories"][e["advisory_id"]]["package"] == pkg
                                    and not affected(state["advisories"][e["advisory_id"]], ver)
                                    for e in state["exposures"].values()))
            self.assertEqual(state, before)
            for name in ["releases", "advisories", "scans", "exposures"]:
                items = list(state[name].items()); rng.shuffle(items); state[name] = dict(items)
            rng.shuffle(state["config"]["deployments"])
            for value in state["scans"].values(): rng.shuffle(value["packages"])
            self.assertEqual(select_upgrades(state, day, slots), upgrades)

    def test_output_order_package_ties_and_numeric_newer_released_only(self):
        state = fixture([deployment("z"), deployment("a"), deployment("off", windows=[1])])
        for pkg in ["z", "a"]:
            for ver in ["2.0.0", "9.0.0", "10.0.0"]: release(state, pkg, ver)
            release(state, pkg, "11.0.0", day=2)
            advisory(state, pkg, pkg=pkg, fixed="10.0.0")
        for did in ["z", "a", "off"]:
            scan(state, did, [{"package": p, "version": "9.0.0"} for p in ["z", "a"]])
        expected = [{"deployment_id": d, "package": p, "version": "10.0.0", "ecosystem": "plain"}
                    for d in ["a", "z"] for p in ["a", "z"]]
        self.assertEqual(select_upgrades(state, 0, 1000), expected)
        self.assertEqual(select_upgrades(state, 0, 1), expected[:1])
        self.assertEqual(select_upgrades(state, 0, 0), [])
        del state["releases"]["a@10.0.0"]
        self.assertEqual([u["package"] for u in select_upgrades(state, 0, 1000)], ["z", "z"])

    def test_loss_beats_starting_policy_with_varying_daily_slots(self):
        state = fixture([deployment("a", 1), deployment("z", 1)])
        for ver in ["1.0.0", "2.0.0", "3.0.0"]: release(state, "pkg", ver)
        advisory(state, "first", severity=90, fixed="2.0.0")
        advisory(state, "second", severity=80, fixed="3.0.0")
        for did in ["a", "z"]: scan(state, did)

        def simulate(starting_policy):
            current = copy.deepcopy(state)
            loss = 0
            for day, slots in enumerate([1, 0, 1, 0, 1, 0, 1, 0, 0, 0]):
                if starting_policy:
                    ranked = []
                    for e in current["exposures"].values():
                        a = current["advisories"][e["advisory_id"]]
                        ranked.append((-(a["severity"] * (5 if day > e["fix_by"] else 1)), e["deployment_id"], a["advisory_id"]))
                    chosen, upgrades = set(), []
                    for _, did, aid in sorted(ranked):
                        if len(upgrades) == slots: break
                        if did in chosen: continue
                        installed = current["scans"][did]["packages"][0]["version"]
                        a = current["advisories"][aid]
                        targets = [v for v in ["1.0.0", "2.0.0", "3.0.0"] if v > installed and not affected(a, v)]
                        if targets:
                            upgrades.append({"deployment_id": did, "package": "pkg", "version": min(targets)})
                            chosen.add(did)
                else:
                    upgrades = select_upgrades(current, day, slots)
                for u in upgrades: scan(current, u["deployment_id"], [{"package": "pkg", "version": u["version"]}], day)
                loss += sum(current["advisories"][e["advisory_id"]]["severity"] * (5 if day > e["fix_by"] else 1)
                            for e in current["exposures"].values())
            return loss
        self.assertEqual(simulate(True), 980)
        self.assertEqual(simulate(False), 340)


class PlanHTTPTests(unittest.TestCase):
    setUp = mutation_tests.MutationTests.setUp
    tearDown = mutation_tests.MutationTests.tearDown
    req = mutation_tests.MutationTests.req

    def seed(self):
        for ver in ["1.0.0", "2.0.0"]:
            self.assertEqual(self.req("POST", "/releases", {"package": "pkg", "version": ver, "day": 0}, "feed")[0], 201)
        self.assertEqual(self.req("POST", "/advisories", {"advisory_id": "A", "package": "pkg", "ranges": [
            {"introduced": None, "fixed": "2.0.0"}], "severity": 90, "likelihood": 1000, "day": 0}, "feed")[0], 201)
        self.assertEqual(self.req("POST", "/deployments/dep/scans", {"day": 0, "packages": [
            {"package": "pkg", "version": "1.0.0"}]}, "scanner")[0], 200)

    def test_exact_plan_durable_no_fleet_mutation_day_and_replay(self):
        self.seed()
        before = copy.deepcopy(self.store.state)
        body = {"day": 7, "slots": 1000}
        first = self.req("POST", "/plans", body, "ops", "plan", True)
        expected = {"plan": {**body, "upgrades": [{"deployment_id": "dep", "package": "pkg", "version": "2.0.0", "ecosystem": "plain"}]}}
        self.assertEqual(first, (201, json.dumps(expected, separators=(",", ":")).encode()))
        self.assertEqual(self.store.state["day"], 7)
        self.assertEqual(self.store.state["plans"], {"7": expected["plan"]})
        for name in ["releases", "advisories", "scans", "config", "exposures", "changes"]:
            self.assertEqual(self.store.state[name], before[name])
        self.assertEqual(Store(self.store.path).state, self.store.state)
        duplicate = self.req("POST", "/plans", body, "ops", "duplicate", True)
        self.assertEqual(json.loads(duplicate[1])["error"]["code"], "already_planned")
        self.assertEqual(self.req("POST", "/plans", {"day": 8, "slots": 0}, "ops")[0], 201)
        self.assertEqual(self.req("POST", "/plans", body, "ops")[1]["error"]["code"], "stale_time")
        self.store.state = Store(self.store.path).state
        snapshot, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        for key, response in [("plan", first), ("duplicate", duplicate)]:
            self.assertEqual(self.req("POST", "/plans", {"slots": 1000, "day": 7}, "ops", key, True), response)
        self.assertEqual(self.store.state, snapshot)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_validation_authorization_and_replay_precedence(self):
        body = {"day": 0, "slots": 1}
        for token, status in [(None, 401), ("bad", 401), ("feed", 403), ("scanner", 403), ("team-a", 403), ("team-b", 403)]:
            self.assertEqual(self.req("POST", "/plans", {}, token, None)[0], status)
        before, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        for bad in [None, [], {}, {"day": 0}, {"slots": 0}, {**body, "extra": 0},
                    *[{**body, "slots": v} for v in [-1, 1001, True, False, 1.0, None, "1"]],
                    *[{**body, "day": v} for v in [-1, True, 0.0, None, "0"]]]:
            self.assertEqual(self.req("POST", "/plans", bad, "ops", "used")[0], 422)
        for key in [None, "", "x" * 201]:
            self.assertEqual(self.req("POST", "/plans", body, "ops", key)[0], 422)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        conn.putrequest("POST", "/plans")
        data = json.dumps(body).encode()
        for name, value in [("Authorization", "Bearer ops"), ("Content-Length", str(len(data))),
                            ("Idempotency-Key", "first"), ("Idempotency-Key", "second")]:
            conn.putheader(name, value)
        conn.endheaders(data)
        response = conn.getresponse()
        self.assertEqual(response.status, 422)
        response.read(); conn.close()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.req("POST", "/plans", body, "ops", "used")[0], 201)
        # Invalid body precedes a repeated key; reuse precedes stale_time and same-day conflict.
        self.assertEqual(self.req("POST", "/plans", {"day": 0, "slots": True}, "ops", "used")[0], 422)
        self.assertEqual(self.req("POST", "/plans", {"day": 0, "slots": 2}, "ops", "used")[1]["error"]["code"], "idempotency_key_reuse")
        self.assertEqual(self.req("POST", "/tokens", {"day": 1, "token": "new", "role": "feed"}, "ops", "used")[1]["error"]["code"], "idempotency_key_reuse")
        self.assertEqual(self.req("POST", "/plans", {"day": 1, "slots": 0}, "ops", "x" * 200)[0], 201)
        self.assertEqual(self.req("POST", "/plans", body, "ops", None)[0], 422)
        self.assertEqual(self.req("POST", "/plans", body, "ops")[1]["error"]["code"], "stale_time")
        self.assertEqual(self.req("POST", "/plans/missing", {}, "ops", "used")[0], 404)

    def test_empty_zero_slots_window_changes_and_plan_does_not_close_exposures(self):
        self.seed()
        self.assertEqual(self.req("POST", "/plans", {"day": 0, "slots": 0}, "ops"),
                         (201, {"plan": {"day": 0, "slots": 0, "upgrades": []}}))
        self.assertEqual(self.req("POST", "/plans", {"day": 1, "slots": 1}, "ops")[1]["plan"]["upgrades"], [])
        self.assertEqual(self.req("POST", "/deployments/dep/changes", {"day": 2, "windows": [2], "criticality": 1}, "ops")[0], 200)
        self.assertEqual(len(self.req("POST", "/plans", {"day": 2, "slots": 1}, "ops")[1]["plan"]["upgrades"]), 1)
        self.assertEqual(len(self.req("GET", "/exposures", token="ops")[1]["exposures"]), 1)
        self.assertEqual(self.req("GET", "/deployments/dep", token="ops")[1]["deployment"]["packages"][0]["version"], "1.0.0")

    def test_atomic_failure_and_concurrent_same_day_requests(self):
        self.seed()
        body = {"day": 7, "slots": 1}
        snapshot, disk = copy.deepcopy(self.store.state), self.store.path.read_bytes()
        with patch("exposure_service.store.os.replace", side_effect=OSError("injected")):
            self.assertEqual(self.req("POST", "/plans", body, "ops", "retry")[0], 500)
        self.assertEqual(self.store.state, snapshot)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(list(self.store.path.parent.iterdir()), [self.store.path])
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda i: self.req("POST", "/plans", body, "ops", "p" + str(i)), range(8)))
        self.assertEqual([status for status, _ in results].count(201), 1)
        self.assertEqual([status for status, _ in results].count(409), 7)
        self.assertTrue(all(payload["error"]["code"] == "already_planned" for status, payload in results if status == 409))
        self.assertEqual(Store(self.store.path).state, self.store.state)


class PlanKillTests(unittest.TestCase):
    def test_plan_and_success_refusal_replays_survive_sigkill(self):
        with tempfile.TemporaryDirectory() as directory:
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            path = Path(directory) / "state.json"
            env = {**os.environ, "PORT": str(port), "STATE_PATH": str(path)}

            def request(route, body=None, token="ops", key=None, method="POST"):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                headers = {"Authorization": "Bearer " + token}
                if key is not None: headers["Idempotency-Key"] = key
                conn.request(method, route, body=None if body is None else json.dumps(body), headers=headers)
                response = conn.getresponse()
                result = response.status, response.read()
                conn.close()
                return result

            def stop(process):
                if process.poll() is None: process.kill()
                process.communicate(timeout=3)

            def start():
                process = subprocess.Popen([sys.executable, "-m", "exposure_service"], env=env,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.addCleanup(stop, process)
                timeout = time.monotonic() + 5
                while time.monotonic() < timeout:
                    if process.poll() is not None: self.fail(str(process.communicate()))
                    try:
                        if request("/health", method="GET")[0] == 200: return process
                    except OSError:
                        time.sleep(.02)
                self.fail("server did not become ready")

            process = start()
            self.assertEqual(request("/_test/reset", config())[0], 204)
            for ver in ["1.0.0", "2.0.0"]:
                self.assertEqual(request("/releases", {"package": "pkg", "version": ver, "day": 0}, "feed", ver)[0], 201)
            self.assertEqual(request("/advisories", {"advisory_id": "A", "package": "pkg", "ranges": [
                {"introduced": None, "fixed": "2.0.0"}], "severity": 90, "likelihood": 0, "day": 0}, "feed", "advisory")[0], 201)
            self.assertEqual(request("/deployments/dep/scans", {"day": 0, "packages": [
                {"package": "pkg", "version": "1.0.0"}]}, "scanner", "scan")[0], 200)
            body = {"day": 7, "slots": 1}
            first = request("/plans", body, key="first")
            self.assertEqual(first, (201, b'{"plan":{"day":7,"slots":1,"upgrades":[{"deployment_id":"dep","package":"pkg","version":"2.0.0","ecosystem":"plain"}]}}'))
            duplicate = request("/plans", body, key="duplicate")
            self.assertEqual(json.loads(duplicate[1])["error"]["code"], "already_planned")
            self.assertEqual(request("/plans", {"day": 8, "slots": 0}, key="advance")[0], 201)
            stale = request("/plans", {"day": 6, "slots": 1}, key="stale")
            self.assertEqual(json.loads(stale[1])["error"]["code"], "stale_time")
            stop(process)
            self.assertEqual(process.returncode, -9)
            disk = path.read_bytes()
            self.assertEqual(json.loads(disk)["plans"]["7"], json.loads(first[1])["plan"])
            restarted = start()
            for key, request_body, expected in [("first", body, first), ("duplicate", body, duplicate),
                                                ("stale", {"day": 6, "slots": 1}, stale)]:
                self.assertEqual(request("/plans", request_body, key=key), expected)
            self.assertEqual(path.read_bytes(), disk)
            self.assertEqual(request("/plans", {"day": 8, "slots": 0}, key="new")[1], duplicate[1])
            self.assertEqual(request("/deployments/dep", method="GET")[0], 200)
            # The new refusal above is durable; subsequent replays are read-only.
            disk = path.read_bytes()
            self.assertEqual(request("/plans", body, key="first"), first)
            self.assertEqual(path.read_bytes(), disk)
            stop(restarted)
