"""Endpoint regressions for severity deadlines and history as known now."""
import copy
import json
import unittest

from exposure_service.store import Store
from tests import test_s1b_mutations as mutations
from tests.test_foundation import config


class DeadlineHistoryTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req

    def reset(self, extra_deployments=(), windows=None):
        cfg = config()
        cfg["deployments"][0]["windows"] = list(range(7)) if windows is None else windows
        cfg["deployments"].extend(extra_deployments)
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))

    def release(self, pkg="pkg", ver="1.0.0", day=0):
        self.assertEqual(self.req("POST", "/releases", {
            "package": pkg, "version": ver, "day": day}, "feed")[0], 201)

    def scan(self, day=1, ver="1.0.0", did="dep", pkg="pkg"):
        packages = [] if ver is None else [{"package": pkg, "version": ver}]
        self.assertEqual(self.req("POST", "/deployments/" + did + "/scans", {
            "day": day, "packages": packages}, "scanner")[0], 200)

    def publish(self, aid="ADV", day=2, severity=90, pkg="pkg", **extra):
        self.assertEqual(self.req("POST", "/advisories", {
            "advisory_id": aid, "package": pkg, "severity": severity,
            "likelihood": 0, "ranges": [{"introduced": None, "fixed": "2.0.0"}],
            "day": day, **extra}, "feed")[0], 201)

    def mutate(self, suffix="amendments", day=3, aid="ADV", key="k", raw=False, **extra):
        return self.req("POST", "/advisories/" + aid + "/" + suffix,
                        {"day": day, **extra}, "feed", key, raw)

    def amend(self, day, aid="ADV", **extra):
        self.assertEqual(self.mutate(day=day, aid=aid, **extra)[0], 200)

    def advance(self, day):
        self.release("clock-" + str(day), day=day)

    def seed(self, severity=90):
        self.reset()
        self.release()
        self.release(ver="2.0.0")
        self.scan()
        self.publish(severity=severity)

    def exposures(self, day=None, query="", token="ops"):
        parts = (["as_of=" + str(day)] if day is not None else [])
        if query:
            parts.append(query)
        result = self.req("GET", "/exposures" + ("?" + "&".join(parts) if parts else ""), token=token)
        self.assertEqual(result[0], 200)
        return result[1]

    def check(self, day, rows, risk, overdue=0, exploited=0, current=False):
        """rows: (deployment, advisory, opened, deadline, exploited, overdue)."""
        payload = self.exposures(None if current else day)
        self.assertFalse(payload["has_more"])
        self.assertEqual([(e["deployment_id"], e["advisory_id"], e["opened_day"],
                           e["fix_by"], e["exploited"], e["overdue"])
                          for e in payload["exposures"]], rows)
        suffix = "" if current else "?as_of=" + str(day)
        self.assertEqual(self.req("GET", "/summary" + suffix, token="ops"), (200, {
            "day": day, "open_exposures": len(rows), "overdue": overdue,
            "exploited_open": exploited, "risk": risk}))

    def plan(self, day, pkg, key="k", raw=False):
        result = self.req("POST", "/plans", {"day": day, "slots": 1}, "ops", key, raw)
        payload = json.loads(result[1]) if raw else result[1]
        self.assertEqual(result[0], 201)
        self.assertEqual(payload, {"plan": {"day": day, "slots": 1, "upgrades": [{
            "deployment_id": "dep", "package": pkg, "ecosystem": "plain", "version": "2.0.0"}]}})
        return result

    def test_all_severity_boundaries_both_directions_and_unrelated_pairs(self):
        self.reset([{"deployment_id": "other", "team_id": "beta", "criticality": 2,
                     "windows": list(range(7))}])
        self.release()
        self.release("otherpkg")
        self.scan()
        self.scan(did="other", pkg="otherpkg")
        self.publish(severity=0)
        self.publish("OTHER", severity=50, pkg="otherpkg")
        unrelated = ("other", "OTHER", 2, 92, False, False)
        self.check(2, [("dep", "ADV", 2, 182, False, False), unrelated], 100, current=True)
        # Independent literal band table, traversed upward and downward.
        for severity, duration in ((0, 180), (39, 180), (40, 90), (69, 90),
                                   (70, 30), (89, 30), (90, 7), (100, 7),
                                   (89, 30), (69, 90), (39, 180), (0, 180)):
            with self.subTest(severity=severity):
                self.amend(20, severity=severity)
                late = duration == 7
                self.check(20, [("dep", "ADV", 2, 2 + duration, False, late), unrelated],
                           5 * severity * (5 if late else 1) + 100,
                           overdue=int(late), current=True)
        self.amend(20, severity=70)
        self.amend(20, ranges=[{"introduced": "1.0.0", "fixed": None}])
        self.check(20, [("dep", "ADV", 2, 32, False, False), unrelated], 450, current=True)
        self.scan(day=21)
        self.check(21, [("dep", "ADV", 2, 32, False, False), unrelated], 450, current=True)

    def test_exact_deadline_overdue_and_severity_moves_into_and_out_of_overdue(self):
        self.seed()
        self.advance(9)
        self.check(9, [("dep", "ADV", 2, 9, False, False)], 450, current=True)
        self.advance(10)
        self.check(10, [("dep", "ADV", 2, 9, False, True)], 2250, overdue=1, current=True)
        self.amend(10, severity=89)
        self.check(10, [("dep", "ADV", 2, 32, False, False)], 445, current=True)
        self.amend(10, severity=100)
        self.check(10, [("dep", "ADV", 2, 9, False, True)], 2500, overdue=1, current=True)
        self.check(9, [("dep", "ADV", 2, 9, False, False)], 450)

    def test_historical_ranges_same_day_reopen_severity_and_withdrawal(self):
        self.seed(severity=39)
        self.amend(4, severity=90)
        self.amend(4, severity=70)
        self.amend(4, ranges=[{"introduced": None, "fixed": "1.0.0"}])
        self.amend(4, severity=100, ranges=[{"introduced": None, "fixed": "2.0.0"}])
        self.amend(6, severity=40)
        self.scan(day=8, ver="2.0.0")
        self.scan(day=9)
        self.assertEqual(self.mutate("withdrawal", 10)[0], 200)
        self.advance(12)
        for day, opened, fix_by, severity in ((2, 2, 182, 39), (3, 2, 182, 39),
                                             (4, 4, 11, 100), (5, 4, 11, 100),
                                             (6, 4, 94, 40), (7, 4, 94, 40), (9, 9, 99, 40)):
            with self.subTest(day=day):
                self.check(day, [("dep", "ADV", opened, fix_by, False, False)], 5 * severity)
        for day in (0, 1, 8, 10, 11, 12):
            self.check(day, [], 0)
        for day, ver, scan_day in ((7, "1.0.0", 1), (8, "2.0.0", 8), (9, "1.0.0", 9)):
            result = self.req("GET", "/deployments/dep?as_of=" + str(day), token="team-a")
            self.assertEqual(result[0], 200)
            self.assertEqual(result[1]["deployment"]["last_scan_day"], scan_day)
            self.assertEqual(result[1]["deployment"]["packages"][0]["version"], ver)

    def test_scan_publication_order_and_continuous_same_day_amendments(self):
        self.reset()
        self.release()
        self.publish("BEFORE", severity=40)
        self.check(2, [], 0)
        self.scan(day=2)
        self.check(2, [("dep", "BEFORE", 2, 92, False, False)], 200)
        self.publish("AFTER", severity=40)
        for aid in ("BEFORE", "AFTER"):
            self.amend(4, aid, severity=90)
            self.amend(4, aid, severity=70)
        self.scan(day=4)
        self.advance(6)
        for day, fix_by, risk in ((2, 92, 400), (3, 92, 400), (4, 32, 700), (5, 32, 700)):
            self.check(day, [("dep", aid, 2, fix_by, False, False)
                             for aid in ("AFTER", "BEFORE")], risk)
        # End-of-day selection takes the last of four amendments and one scan.
        self.assertEqual(sum(e["day"] == 4 for e in self.store.state["history"]), 5)

    def test_backdated_flag_reinterprets_history_without_changing_other_revisions(self):
        self.seed()
        self.amend(5, severity=70)
        self.amend(8, ranges=[{"introduced": None, "fixed": "1.0.0"}])
        before_rows = [("dep", "ADV", 2, 9, False, False)]
        self.check(4, before_rows, 450)
        self.check(6, [("dep", "ADV", 2, 32, False, False)], 350)
        historical = copy.deepcopy(self.store.state["history"])
        self.assertEqual(self.mutate("exploited", 10, since=4)[0], 200)
        self.assertEqual(self.store.state["history"][:-1], historical)
        self.check(3, before_rows, 450)
        self.check(4, [("dep", "ADV", 2, 9, True, False)], 4500, exploited=1)
        for day in (5, 6, 7):
            self.check(day, [("dep", "ADV", 2, 32, True, False)], 3500, exploited=1)
        self.check(8, [], 0)
        self.assertEqual(self.mutate("withdrawal", 12)[0], 200)
        self.check(4, [("dep", "ADV", 2, 9, True, False)], 4500, exploited=1)
        self.check(12, [], 0, current=True)

    def test_omitted_since_keeps_flag_day_boundary_after_withdrawal(self):
        self.seed()
        self.assertEqual(self.mutate("exploited", 11)[0], 200)
        self.assertEqual(self.mutate("withdrawal", 13)[0], 200)
        self.check(9, [("dep", "ADV", 2, 9, False, False)], 450)
        self.check(10, [("dep", "ADV", 2, 9, False, True)], 2250, overdue=1)
        self.check(11, [("dep", "ADV", 2, 9, True, True)], 22500, overdue=1, exploited=1)
        self.check(12, [("dep", "ADV", 2, 9, True, True)], 22500, overdue=1, exploited=1)
        self.check(13, [], 0)

    def test_historical_filters_pagination_access_and_reads_are_side_effect_free(self):
        self.seed(severity=70)
        self.publish("Z", day=2, severity=40)
        self.amend(4, severity=100)
        self.assertEqual(self.mutate("exploited", 10, since=2)[0], 200)
        exported = self.req("GET", "/_test/export")[1]
        disk = self.store.path.read_bytes()
        expected = self.exposures(3)["exposures"]
        first = self.exposures(3, "limit=1&deployment_id=dep&ecosystem=plain", "team-a")
        self.assertEqual(first, {"exposures": expected[:1], "has_more": True})
        second = self.exposures(3, "limit=1&after=dep/ADV", "team-a")
        self.assertEqual(second, {"exposures": expected[1:], "has_more": False})
        self.assertEqual(self.exposures(3, token="team-b"), {"exposures": [], "has_more": False})
        self.assertEqual(self.exposures(3, "ecosystem=wren"), {"exposures": [], "has_more": False})
        self.assertEqual(self.req("GET", "/summary?as_of=3", token="team-a")[0], 403)
        self.check(3, [("dep", "ADV", 2, 32, True, False),
                       ("dep", "Z", 2, 92, False, False)], 3700, exploited=1)
        self.check(10, [("dep", "ADV", 2, 9, True, True),
                        ("dep", "Z", 2, 92, False, False)], 25200,
                   overdue=1, exploited=1, current=True)
        self.assertEqual(self.req("GET", "/_test/export")[1], exported)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def competing(self, windows=None, severity_a=90):
        self.reset(windows=windows)
        for pkg in ("alpha", "beta"):
            self.release(pkg)
            self.release(pkg, "2.0.0")
        self.assertEqual(self.req("POST", "/deployments/dep/scans", {"day": 1, "packages": [
            {"package": p, "version": "1.0.0"} for p in ("alpha", "beta")]}, "scanner")[0], 200)
        self.publish("A", severity=severity_a, pkg="alpha")
        self.publish("B", severity=89, pkg="beta")

    def test_plan_priority_changes_with_severity_deadline_and_overdue(self):
        self.competing()
        self.plan(10, "alpha")  # 5*90*5*1000 = 2,250,000 > 445,000.
        self.amend(10, "A", severity=60)  # A deadline becomes 92, score 300,000.
        original = self.plan(11, "beta", key="recorded", raw=True)
        self.amend(11, "B", severity=0)
        self.plan(12, "alpha")
        self.amend(12, "B", severity=100)
        self.plan(13, "beta")  # B deadline 9: 2,500,000 > 300,000.
        self.assertEqual(self.mutate("exploited", 14, "A", since=2)[0], 200)
        self.plan(14, "alpha")  # A scores 3,000,000 after the flag.
        self.assertEqual(self.req("POST", "/plans", {"day": 11, "slots": 1},
                                  "ops", "recorded", True), original)

    def test_plan_horizon_crosses_revised_deadline(self):
        for windows, expected in ((list(range(7)), "beta"), ([2], "alpha")):
            with self.subTest(windows=windows):
                self.competing(windows=windows, severity_a=70)
                self.assertEqual(self.mutate("withdrawal", 9, "B")[0], 200)
                self.publish("C", day=9, severity=100, pkg="beta")
                self.amend(9, "A", severity=90)
                # A moves from fix_by 32 to 9, and C is due on 16. On day 9,
                # A scores 450,000 vs. C's 500,000. Across [9, 15], A scores
                # 5*90*(1+6*5)*1000 = 13,950,000 vs. C's 3,500,000.
                self.plan(9, expected)

    def test_plan_priority_on_exploit_flag_day(self):
        self.competing(severity_a=70)
        self.amend(2, "B", severity=39)
        self.plan(8, "alpha")  # 350,000 vs. 195,000.
        self.assertEqual(self.mutate("exploited", 9, "B")[0], 200)
        self.plan(9, "beta")  # B now scores 5*39*10*1000 = 1,950,000.

    def test_new_exposure_penalty_opens_on_plan_day(self):
        self.competing(windows=[3])  # horizon 7 days, [10, 16].
        self.amend(3, "A", severity=90)
        self.amend(3, "B", severity=80)
        self.publish("TRAP", day=3, severity=100, pkg="alpha",
                     ranges=[{"introduced": "2.0.0", "fixed": None}])
        # At 10: A overdue benefit 5*90*5*7=15750, minus new trap
        # 5*100*7=3500 gives 12250; B benefit 5*80*7=2800.
        # Incorrectly opening trap on publication day would make it overdue
        # during the horizon, reversing the order. Correct opening is day 10.
        self.plan(10, "alpha")

    def test_restart_roundtrip_views_new_plans_and_success_refusal_replay(self):
        self.competing()
        self.publish("C", severity=20, pkg="alpha")
        amend_body = {"day": 3, "severity": 40}
        amended = self.req("POST", "/advisories/A/amendments", amend_body, "feed", "amend", True)
        self.assertEqual(amended[0], 200)
        recorded = self.plan(4, "beta", key="plan", raw=True)
        self.amend(5, "A", ranges=[{"introduced": None, "fixed": "1.0.0"}])
        self.amend(6, "A", severity=100, ranges=[{"introduced": None, "fixed": "2.0.0"}])
        flagged = self.mutate("exploited", 10, "B", key="flag", raw=True, since=2)
        self.assertEqual(flagged[0], 200)
        withdrawn = self.mutate("withdrawal", 11, "C", key="withdraw", raw=True)
        self.assertEqual(withdrawn[0], 200)
        refused = self.mutate("amendments", 11, "C", key="refusal", raw=True, severity=80)
        self.assertEqual(refused[0], 409)
        self.assertEqual(json.loads(refused[1])["error"]["code"], "withdrawn")
        self.check(11, [("dep", "A", 6, 13, False, False),
                        ("dep", "B", 2, 32, True, False)], 4950, exploited=1, current=True)
        exported = self.req("GET", "/_test/export")[1]
        paths = [p + suffix for p in ("/exposures", "/summary")
                 for suffix in ("", "?as_of=2", "?as_of=3", "?as_of=5", "?as_of=6", "?as_of=10", "?as_of=11")]
        baseline = {p: self.req("GET", p, token="ops", raw_response=True) for p in paths}

        def verify_fixture():
            for path, expected in baseline.items():
                self.assertEqual(self.req("GET", path, token="ops", raw_response=True), expected, path)
            self.assertEqual(self.req("POST", "/advisories/A/amendments", amend_body,
                                      "feed", "amend", True), amended)
            self.assertEqual(self.mutate("exploited", 10, "B", key="flag", raw=True, since=2), flagged)
            self.assertEqual(self.mutate("withdrawal", 11, "C", key="withdraw", raw=True), withdrawn)
            self.assertEqual(self.mutate("amendments", 11, "C", key="refusal", raw=True, severity=80), refused)
            self.assertEqual(self.req("POST", "/plans", {"day": 4, "slots": 1},
                                      "ops", "plan", True), recorded)
            self.assertEqual(self.req("GET", "/_test/export")[1], exported)
            # B scores 4,450,000 with the imported flag vs. A's 500,000.
            return self.plan(12, "beta", raw=True)

        self.server.store = self.store = Store(self.store.path)
        after_restart = verify_fixture()
        self.reset()
        self.assertEqual(self.req("POST", "/_test/import", exported)[0], 204)
        self.assertEqual(verify_fixture(), after_restart)

    def test_inherited_opening_deadlines_are_reinterpreted_without_rewriting_export(self):
        self.competing()
        self.amend(10, "A", severity=40)
        exported = self.req("GET", "/_test/export")[1]
        # Model 4B2 persistence by retaining A's opening deadline after amendment.
        exported["exposures"]["dep/A"]["fix_by"] = 9
        exported["history"][-1]["state"]["exposures"]["dep/A"]["fix_by"] = 9
        self.assertEqual(self.req("POST", "/_test/import", exported)[0], 204)
        b = ("dep", "B", 2, 32, False, False)
        self.check(9, [("dep", "A", 2, 9, False, False), b], 895)
        revised = [("dep", "A", 2, 92, False, False), b]
        self.check(10, revised, 645)
        self.check(10, revised, 645, current=True)
        self.assertEqual(self.req("GET", "/_test/export")[1], exported)
        # Corrected A scores 200,000 vs. B's 445,000. The stale deadline gives A 1,000,000.
        self.plan(11, "beta")
        self.assertEqual(self.req("GET", "/_test/export")[1]["history"][:-1], exported["history"])


if __name__ == "__main__":
    unittest.main()
