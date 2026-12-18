"""Stage 4B2 feed mutations, current reconciliation, planning and durable retry."""
import copy
import json
import unittest

from exposure_service.store import Store
from tests import test_s1b_mutations as mutations
from tests.test_foundation import config


class AdvisoryMutationTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req

    def publish(self, aid="ADV", day=3, **extra):
        body = {"advisory_id": aid, "package": "pkg", "ranges": self.ranges(None, "2.0.0"),
                "severity": 90, "likelihood": 100, "day": day, **extra}
        status, result = self.req("POST", "/advisories", body, "feed")
        self.assertEqual(status, 201)
        expected = {k: v for k, v in body.items() if k != "day"}
        expected.update(ecosystem=body.get("ecosystem", "plain"), published_day=day,
                        exploited_day=None, amended_day=None, withdrawn_day=None)
        self.assertEqual(result, {"advisory": expected})
        return expected

    @staticmethod
    def ranges(low, high):
        return [{"introduced": low, "fixed": high}]

    def mutate(self, suffix, body, aid="ADV", key="k", token="feed", raw=False):
        return self.req("POST", "/advisories/" + aid + "/" + suffix, body, token, key, raw)

    def error(self, result, status, code):
        self.assertEqual(result[0], status)
        payload = json.loads(result[1]) if isinstance(result[1], bytes) else result[1]
        self.assertEqual(payload["error"]["code"], code)

    def business_state(self):
        return {k: copy.deepcopy(v) for k, v in self.store.state.items() if k != "idempotency"}

    def check_record(self, expected):
        self.assertEqual(self.req("GET", "/advisories/" + expected["advisory_id"], token="ops"),
                         (200, {"advisory": expected}))

    def release(self, ver, day=1, **extra):
        self.assertEqual(self.req("POST", "/releases", {"package": "pkg", "version": ver,
                                                      "day": day, **extra}, "feed")[0], 201)

    def scan(self, ver="1.0.0", day=2, did="dep", **extra):
        self.assertEqual(self.req("POST", "/deployments/" + did + "/scans",
                                 {"day": day, "packages": [{"package": "pkg", "version": ver, **extra}]},
                                 "scanner")[0], 200)

    def test_partial_combined_amendments_and_day_only_withdrawal(self):
        expected = self.publish()
        for body in ({"day": 4, "severity": 0},
                     {"day": 5, "ranges": self.ranges("1.0.0", None)},
                     {"day": 5, "severity": 100, "ranges": self.ranges(None, "3.0.0")}):
            with self.subTest(body=body):
                expected.update({k: v for k, v in body.items() if k != "day"}, amended_day=body["day"])
                self.assertEqual(self.mutate("amendments", body), (200, {"advisory": expected}))
                self.check_record(expected)
        self.error(self.mutate("amendments", {"day": 5}), 422, "validation_failed")
        expected["exploited_day"] = 3
        self.assertEqual(self.mutate("exploited", {"day": 5, "since": 3}), (200, {"advisory": expected}))
        expected["withdrawn_day"] = 6
        self.assertEqual(self.mutate("withdrawal", {"day": 6}), (200, {"advisory": expected}))
        self.check_record(expected)

    def test_amend_legacy_shaped_advisory_and_ecosystem_sensitive_ranges(self):
        expected = self.publish(ecosystem="wren")
        exported = self.req("GET", "/_test/export")[1]
        for view in [exported] + [entry["state"] for entry in exported["history"]]:
            for item in view["advisories"].values():
                del item["amended_day"]
                del item["withdrawn_day"]
        self.assertEqual(self.req("POST", "/_test/import", exported)[0], 204)
        ranges = self.ranges("2.0.0-rc.1", "2.0.0") * 10
        expected.update(ranges=ranges, amended_day=4)
        self.assertEqual(self.mutate("amendments", {"day": 4, "ranges": ranges}), (200, {"advisory": expected}))
        self.check_record(expected)
        self.publish("PLAIN", day=4)
        self.error(self.mutate("amendments", {"day": 4, "ranges": ranges}, "PLAIN"), 422, "validation_failed")
        # The wren ordering of prerelease and final versions must also be enforced.
        self.error(self.mutate("amendments", {"day": 4, "ranges": self.ranges("2.0.0", "2.0.0-rc.1")}),
                   422, "validation_failed")

    def test_validation_is_atomic_and_does_not_reserve_keys(self):
        self.publish()
        bad_amendments = [None, [], {}, {"severity": 30}, {"day": 4},
                          {"day": 4, "severity": 20, "extra": 1}]
        bad_amendments += [{"day": value, "severity": 30} for value in (None, True, False, -1, 4.0, "4", [], {})]
        bad_amendments += [{"day": 4, "severity": value} for value in (None, True, False, -1, 101, 1.0, "30", [], {})]
        bad_amendments += [{"day": 4, "ranges": value} for value in (
            None, {}, "ranges", [], self.ranges(None, None) * 11, [{}],
            [{"introduced": None, "fixed": "2.0.0", "extra": 1}],
            self.ranges("2.0.0", "1.0.0"), self.ranges("1.0.0", "1.0.0"),
            self.ranges(True, None), self.ranges(None, "bad"))]
        bad_withdrawals = [None, [], {}, {"day": 4, "severity": 20}, {"day": 4, "ranges": []}]
        bad_withdrawals += [{"day": value} for value in (None, True, False, -1, 4.0, "4", [], {})]
        before = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        for suffix, bodies in (("amendments", bad_amendments), ("withdrawal", bad_withdrawals)):
            for body in bodies:
                with self.subTest(suffix=suffix, body=body):
                    self.error(self.mutate(suffix, body, key="invalid"), 422, "validation_failed")
                    self.assertEqual(self.store.state, before)
                    self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.mutate("amendments", {"day": 4, "severity": 40}, key="invalid")[0], 200)

    def test_auth_path_and_required_key_precede_body_for_all_subresources(self):
        self.publish()
        before = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        for suffix, valid in (("amendments", {"day": 4, "severity": 40}),
                              ("withdrawal", {"day": 4}), ("exploited", {"day": 4})):
            for token, status, code in ((None, 401, "unauthenticated"), ("bad", 401, "unauthenticated"),
                                        ("ops", 403, "forbidden"), ("scanner", 403, "forbidden"),
                                        ("team-a", 403, "forbidden")):
                self.error(self.mutate(suffix, {}, "missing", None, token), status, code)
            self.error(self.mutate(suffix, {}, "missing", key="unreserved"), 404, "not_found")
            self.error(self.mutate(suffix, valid, key=None), 422, "validation_failed")
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.mutate("amendments", {"day": 4, "severity": 40}, key="unreserved")[0], 200)

    def test_withdrawn_precedence_refusal_isolation_and_replay(self):
        self.release("1.0.0")
        self.scan()
        self.publish()
        self.assertEqual(self.mutate("exploited", {"day": 4})[0], 200)
        self.assertEqual(self.mutate("withdrawal", {"day": 5})[0], 200)
        before = self.business_state()
        for suffix, body in (("amendments", {"day": 8, "severity": 20}),
                             ("withdrawal", {"day": 8}),
                             ("exploited", {"day": 8, "since": 0})):
            with self.subTest(suffix=suffix):
                count = len(self.store.state["idempotency"])
                self.error(self.mutate(suffix, body), 409, "withdrawn")
                self.assertEqual(self.business_state(), before)
                self.assertEqual(len(self.store.state["idempotency"]), count + 1)
                self.error(self.mutate(suffix, {**body, "day": 4}), 409, "stale_time")
                self.assertEqual(self.business_state(), before)
        refusal = self.mutate("amendments", {"day": 5, "severity": 10}, key="refusal", raw=True)
        self.error(refusal, 409, "withdrawn")
        self.release("2.0.0", day=9)
        current = self.business_state()
        self.assertEqual(self.mutate("amendments", {"day": 5, "severity": 10}, key="refusal", raw=True), refusal)
        self.assertEqual(self.business_state(), current)
        # Withdrawn also wins over before_publication when not already exploited.
        self.publish("UNFLAGGED", day=9)
        self.assertEqual(self.mutate("withdrawal", {"day": 9}, "UNFLAGGED")[0], 200)
        self.error(self.mutate("exploited", {"day": 9, "since": 0}, "UNFLAGGED"), 409, "withdrawn")

    def test_current_range_lifecycle_same_day_and_unrelated_exposures(self):
        cfg = config()
        cfg["deployments"].append({**cfg["deployments"][0], "deployment_id": "other"})
        self.assertEqual(self.req("POST", "/_test/reset", cfg)[0], 204)
        self.release("1.0.0")
        self.release("2.0.0")
        self.release("1.0.0", ecosystem="wren")
        self.scan()
        self.scan("2.0.0", did="other")
        self.publish()
        self.publish("OTHER", ranges=self.ranges(None, None))
        self.publish("WREN", ecosystem="wren", ranges=self.ranges(None, None))
        unrelated = {k: copy.deepcopy(v) for k, v in self.store.state["exposures"].items() if k.endswith("/OTHER")}
        original = copy.deepcopy(self.store.state["exposures"]["dep/ADV"])
        self.assertEqual(self.mutate("amendments", {"day": 4, "ranges": self.ranges(None, "3.0.0")})[0], 200)
        self.assertEqual(self.store.state["exposures"]["dep/ADV"], original)
        self.assertEqual(self.store.state["exposures"]["other/ADV"]["opened_day"], 4)
        self.assertEqual(self.mutate("amendments", {"day": 4, "ranges": self.ranges("2.0.0", "3.0.0")})[0], 200)
        self.assertNotIn("dep/ADV", self.store.state["exposures"])
        self.assertEqual(self.mutate("amendments", {"day": 4, "ranges": self.ranges(None, "3.0.0")})[0], 200)
        self.assertEqual(self.store.state["exposures"]["dep/ADV"]["opened_day"], 4)
        self.assertEqual(self.store.state["exposures"]["dep/ADV"]["fix_by"], 11)
        self.assertEqual(self.mutate("withdrawal", {"day": 5})[0], 200)
        self.assertEqual(self.store.state["exposures"], unrelated)
        self.scan(day=6)
        self.scan("2.0.0", day=6, did="other")
        self.assertEqual(self.store.state["exposures"], unrelated)
        # A scan in the other ecosystem still opens its own active advisory.
        self.scan(day=6, ecosystem="wren")
        self.assertEqual(set(self.store.state["exposures"]), {"dep/WREN", "other/OTHER"})
        result = self.req("GET", "/exposures", token="ops")
        self.assertEqual(result[0], 200)
        self.assertEqual([(e["deployment_id"], e["advisory_id"], e["opened_day"]) for e in result[1]["exposures"]],
                         [("dep", "WREN", 6), ("other", "OTHER", 3)])
        self.assertEqual(self.req("GET", "/summary", token="ops"),
                         (200, {"day": 6, "open_exposures": 2, "overdue": 0, "exploited_open": 0, "risk": 900}))

    def test_planning_with_only_withdrawn_advisory_has_no_upgrade(self):
        self.release("1.0.0")
        self.release("2.0.0")
        self.scan()
        self.publish()
        self.assertEqual(self.mutate("withdrawal", {"day": 4})[0], 200)
        self.assertEqual(self.req("POST", "/plans", {"day": 6, "slots": 1}, "ops"),
                         (201, {"plan": {"day": 6, "slots": 1, "upgrades": []}}))

    def test_planning_ignores_retired_candidate_penalty_and_preserves_recorded_plan(self):
        for ver in ("1.0.0", "2.0.0", "3.0.0"):
            self.release(ver)
        self.scan()
        self.publish(severity=20)
        self.publish("TRAP", severity=100, ranges=self.ranges("2.0.0", "3.0.0"))
        body = {"day": 6, "slots": 1}
        recorded = self.req("POST", "/plans", body, "ops", "recorded", True)
        self.assertEqual(recorded[0], 201)
        self.assertEqual(json.loads(recorded[1])["plan"]["upgrades"][0]["version"], "3.0.0")
        self.assertEqual(self.mutate("withdrawal", {"day": 6}, "TRAP")[0], 200)
        self.assertEqual(self.req("POST", "/plans", {"day": 7, "slots": 1}, "ops"),
                         (201, {"plan": {"day": 7, "slots": 1, "upgrades": [
                             {"deployment_id": "dep", "package": "pkg", "version": "2.0.0", "ecosystem": "plain"}]}}))
        self.assertEqual(self.req("POST", "/plans", body, "ops", "recorded", True), recorded)

    def test_success_refusal_replay_restart_and_export_import(self):
        self.release("1.0.0")
        self.scan()
        expected = self.publish()
        self.publish("OTHER")
        amend = {"day": 4, "ranges": self.ranges(None, "1.0.0"), "severity": 30}
        amended = self.mutate("amendments", amend, key="amend", raw=True)
        expected.update(ranges=amend["ranges"], severity=30, amended_day=4)
        self.assertEqual(amended[0], 200)
        self.assertEqual(json.loads(amended[1]), {"advisory": expected})
        withdrawn = self.mutate("withdrawal", {"day": 5}, key="withdraw", raw=True)
        expected["withdrawn_day"] = 5
        self.assertEqual(withdrawn[0], 200)
        self.assertEqual(json.loads(withdrawn[1]), {"advisory": expected})
        refusal = self.mutate("withdrawal", {"day": 5}, key="refusal", raw=True)
        self.error(refusal, 409, "withdrawn")
        # Caller identity namespaces survive rotation and cross-caller equal keys.
        self.assertEqual(self.req("POST", "/deployments/dep/scans", {"day": 6, "packages": []},
                                 "scanner", "amend")[0], 200)
        self.assertEqual(self.req("POST", "/tokens", {"role": "feed", "token": "rotated", "day": 7}, "ops")[0], 200)
        for suffix, body, aid, key in (("amendments", {**amend, "severity": 31}, "ADV", "amend"),
                                       ("amendments", amend, "OTHER", "amend"),
                                       ("withdrawal", {"day": 5}, "ADV", "amend"),
                                       ("withdrawal", {"day": 6}, "ADV", "withdraw"),
                                       ("withdrawal", {"day": 5}, "OTHER", "withdraw")):
            self.error(self.mutate(suffix, body, aid, key, "rotated"), 409, "idempotency_key_reuse")
        self.error(self.mutate("amendments", {"day": 4}, key="amend", token="rotated"), 422, "validation_failed")
        self.error(self.mutate("withdrawal", {"day": 5, "extra": 1}, key="withdraw", token="rotated"), 422, "validation_failed")
        exported = self.req("GET", "/_test/export")[1]
        for transfer in ("restart", "export/reset/import"):
            with self.subTest(transfer=transfer):
                if transfer == "restart":
                    self.server.store = self.store = Store(self.store.path)
                else:
                    self.assertEqual(self.req("POST", "/_test/reset", config())[0], 204)
                    self.assertEqual(self.req("POST", "/_test/import", exported)[0], 204)
                self.assertEqual(self.req("GET", "/_test/export")[1], exported)
                self.check_record(expected)
                self.assertEqual(self.store.state["exposures"], {})
                self.assertEqual(self.mutate("amendments", dict(reversed(list(amend.items()))), key="amend", token="rotated", raw=True), amended)
                self.assertEqual(self.mutate("withdrawal", {"day": 5}, key="withdraw", token="rotated", raw=True), withdrawn)
                self.assertEqual(self.mutate("withdrawal", {"day": 5}, key="refusal", token="rotated", raw=True), refusal)
                self.assertEqual(self.req("GET", "/_test/export")[1], exported)
        # Successful history retains both the revised values and reconciled close.
        snapshot = next(entry["state"] for entry in exported["history"]
                        if entry["day"] == 4 and entry["state"]["advisories"]["ADV"]["amended_day"] == 4)
        self.assertEqual(snapshot["advisories"]["ADV"]["ranges"], amend["ranges"])
        self.assertNotIn("dep/ADV", snapshot["exposures"])
        self.assertIn("dep/OTHER", snapshot["exposures"])


if __name__ == "__main__":
    unittest.main()
