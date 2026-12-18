"""4C3: read the effective end of a day inside an acceptance prefix."""
import json
import unittest
from unittest.mock import patch

from tests import test_s1b_mutations as mutations
from tests import test_s4_c2a_moments as moments
from tests.test_foundation import config
from tests.test_s4_c2b2_late_scans import DEP_PATH, VULNERABLE, release, scan


ROUTES = ("/exposures", "/summary")
WREN = {**VULNERABLE, "ecosystem": "wren"}


def row(opened, *, package=VULNERABLE, via=("pkg",), fix_by=None,
        exploited=False, overdue=False):
    return {**package, "deployment_id": "dep", "advisory_id": "ADV",
            "opened_day": opened, "fix_by": opened + 7 if fix_by is None else fix_by,
            "via": list(via), "exploited": exploited, "overdue": overdue, "accepted_until": None}


def totals(day, count, risk, *, overdue=0, exploited=0):
    return {"day": day, "open_exposures": count, "overdue": overdue,
            "exploited_open": exploited, "risk": risk}


class KnownReadTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req
    post = moments.DurableMomentTests.post
    export = moments.DurableMomentTests.export
    reopen = moments.DurableMomentTests.reopen
    transfer = moments.DurableMomentTests.transfer
    stage3_client = moments.DurableMomentTests.stage3_client

    def publish(self, day=1, *, aid="ADV", severity=90, eco="plain", key="k"):
        return "/advisories", {"advisory_id": aid, "package": "pkg", "ecosystem": eco,
                               "day": day, "severity": severity, "likelihood": 100,
                               "ranges": [{"introduced": None, "fixed": "2.0.0"}]}, "feed", key

    def advance(self, day):
        self.post(release(day, {**VULNERABLE, "package": f"clock-{day}"}), 201)

    def get(self, path, token="ops"):
        status, body = self.req("GET", path, token=token)
        self.assertEqual(status, 200, (path, body))
        return body

    def error(self, path, status, code, message=None, *, token="ops"):
        received, body = self.req("GET", path, token=token)
        self.assertEqual((received, body["error"]["code"]), (status, code), path[:120])
        if message is not None:
            self.assertEqual(body["error"]["message"], message, path[:120])

    def assert_views(self, query, rows, summary):
        self.assertEqual(self.get("/exposures" + query), {"exposures": rows, "has_more": False}, query)
        self.assertEqual(self.get("/summary" + query), summary, query)

    def capture_reads(self, queries):
        def images():
            return (self.req("GET", "/_test/export", raw_response=True),
                    self.store.path.read_bytes())

        before = images()
        with patch.object(self.store, "replace") as replace:
            responses = tuple(self.req("GET", route + query, token="ops", raw_response=True)
                              for query in queries for route in ROUTES)
            replace.assert_not_called()
        self.assertEqual(images(), before)
        return responses

    def test_query_bounds_decimal_syntax_and_scope(self):
        for route in ROUTES:
            self.assertEqual(self.get(route + "?as_of=0&known=0"), self.get(route))
        self.advance(9)
        for route in ROUTES:
            plain = self.get(route + "?as_of=2")
            for suffix in ("?as_of=2&known=2", "?as_of=002&known=009",
                           "?as_of=" + "0" * 5000 + "2&known=" + "0" * 5000 + "9"):
                self.assertEqual(self.get(route + suffix), plain)
            for suffix in ("?known=2", "?as_of=2&known=2&known=3", "?as_of=2&known"):
                self.error(route + suffix, 422, "validation_failed")
            for value in ("", "-1", "+2", "%2B2", "2.0", "0x2", "%202", "%D9%A2",
                          "abc", "1", "10", "9" * 5000):
                with self.subTest(route=route, value=value[:20]):
                    self.error(route + "?as_of=2&known=" + value, 422, "validation_failed")
        self.error(DEP_PATH + "?as_of=2&known=2", 422, "validation_failed")
        # Summary still ignores its other query parameters as it did before.
        self.assertEqual(self.get("/summary?extra=0&extra=1"), self.get("/summary"))

    def test_pagination_and_full_as_of_validation_precede_known(self):
        self.advance(8)
        competing = "&as_of=nope&known=1&known=2"
        for query, message in (("limit=abc", "Invalid limit"), ("after=bad", "Invalid cursor")):
            self.error("/exposures?" + query + competing, 422, "validation_failed", message)
        for route in ROUTES:
            self.error(route + "?as_of=nope&known=1&known=2", 422, "validation_failed", "Invalid as_of")
            self.error(route + "?as_of=9&known=bad", 422, "validation_failed", "Integer outside allowed range")
            for as_of in ("", "1.0", "2&as_of=3"):
                invalid_as_of = self.req("GET", f"{route}?as_of={as_of}", token="ops")
                self.assertEqual(invalid_as_of[0], 422)
                self.assertEqual(self.req("GET", f"{route}?as_of={as_of}&known=bad&known=", token="ops"),
                                 invalid_as_of)

        # Import just the old-format day-8 image, with no usable earlier history.
        legacy = self.export()["history"][-1]["state"]
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        self.assertEqual(self.export()["history_floor"], 8)
        for route in ROUTES:
            self.error(route + "?as_of=7&known=8&known=", 422, "validation_failed",
                       "as_of is before the reconstructible history")
            self.error(route + "?as_of=8&known=8&known=", 422, "validation_failed", "Repeated known")
            self.assertEqual(self.get(route + "?as_of=8&known=8"), self.get(route + "?as_of=8"))

    def test_acceptance_prefix_rebuilds_rewritten_retained_snapshot(self):
        self.post(release(1), 201)
        self.post(self.publish(), 201)
        self.post(scan(2, VULNERABLE), 200)
        refusal = self.post(release(99, key="high-day-refusal"), 409)
        self.assertEqual(json.loads(refusal[1])["error"]["code"], "already_released")
        matching = scan(4, VULNERABLE, key="matching-day-four")
        matched = self.post(matching, 200)
        self.assertEqual(self.get("/exposures?as_of=4")["exposures"], [row(2)])
        self.advance(5)
        late = self.post(scan(3), 200)
        self.assertEqual(json.loads(late[1])["deployment"]["packages"], [VULNERABLE])
        self.assertEqual(json.loads(late[1])["deployment"]["last_scan_day"], 4)
        self.advance(7)
        self.post(scan(4), 200)
        self.assertEqual(self.post(matching, 200), matched)

        document = self.export()
        self.assertEqual([moment["day"] for moment in document["moments"]], [1, 1, 2, 4, 5, 3, 7, 4])
        earlier_day_four = next(entry["state"] for entry in document["history"] if entry["day"] == 4)
        self.assertEqual(earlier_day_four["exposures"]["dep/ADV"]["opened_day"], 4)
        for known, opened in ((4, 2), (5, 4), (6, 4), (7, None), (None, None)):
            with self.subTest(known=known):
                query = "?as_of=4" + ("" if known is None else f"&known={known}")
                self.assert_views(query, [] if opened is None else [row(opened)],
                                  totals(4, 0, 0) if opened is None else totals(4, 1, 450))
        queries = ("?as_of=4&known=4", "?as_of=4&known=5", "?as_of=4&known=6",
                   "?as_of=4&known=7", "?as_of=4", "?as_of=4&known=8")
        expected = self.capture_reads(queries)
        self.reopen()
        self.assertEqual(self.capture_reads(queries), expected)
        # Reorder across days only, preserving ties, and round-trip via reset/import.
        document["history"].sort(key=lambda entry: -entry["day"])
        self.assertEqual([entry["day"] for entry in document["history"]], [7, 5, 4, 4, 3, 2, 1, 1])
        self.transfer(document)
        self.assertEqual(self.export(), document)
        self.assertEqual(self.capture_reads(queries), expected)

    def test_reconstruction_uses_the_retained_report_not_its_cached_response(self):
        self.post(release(1), 201)
        self.post(self.publish(), 201)
        self.post(scan(3, VULNERABLE), 200)
        self.post(scan(8, VULNERABLE), 200)
        report = self.post(scan(6), 200)
        # The accepted day-6 report was empty, but its response showed day 8.
        deployment = json.loads(report[1])["deployment"]
        self.assertEqual((deployment["last_scan_day"], deployment["packages"]), (8, [VULNERABLE]))
        self.assert_views("?as_of=6", [], totals(6, 0, 0))
        self.advance(10)
        self.post(scan(5), 200)
        self.assert_views("?as_of=5", [], totals(5, 0, 0))
        self.assert_views("?as_of=5&known=8", [row(3)], totals(5, 1, 450))
        # Rebuild past the omitted day-5 scan, using the retained day-6 report.
        self.assert_views("?as_of=6&known=8", [], totals(6, 0, 0))
        self.assert_views("?as_of=8&known=8", [row(8)], totals(8, 1, 450))

    def test_day_read_fields_and_backdated_exploit_knowledge(self):
        later_version = {**VULNERABLE, "version": "1.5.0"}
        root = {**VULNERABLE, "package": "root"}
        self.post(release(1), 201)
        self.post(release(1, later_version), 201)
        self.post(("/releases", {**root, "day": 1, "requires": [
            {"package": "pkg", "range": {"introduced": None, "fixed": None}}]}, "feed", "k"), 201)
        self.post(self.publish(severity=75), 201)
        self.post(scan(2, VULNERABLE, root), 200)
        self.post((DEP_PATH + "/changes", {"day": 8, "criticality": 3}, "ops", "k"), 200)
        self.post(("/advisories/ADV/amendments", {"day": 9, "severity": 90}, "feed", "k"), 200)
        self.advance(12)
        self.post(("/advisories/ADV/exploited", {"day": 13, "since": 10}, "feed", "k"), 200)
        self.post(("/advisories/ADV/amendments", {"day": 14, "severity": 65, "ranges": [
            {"introduced": "1.4.0", "fixed": "2.0.0"}]}, "feed", "k"), 200)
        self.post((DEP_PATH + "/changes", {"day": 14, "criticality": 5}, "ops", "k"), 200)
        self.advance(16)
        self.post(scan(7, later_version), 200)

        # There is no day-10 request. The last eligible image is from day 9,
        # which is also the deadline and precedes the backdated exploit day.
        self.assert_views("?as_of=9&known=13", [row(2, via=("root",))], totals(9, 1, 270))
        self.assert_views("?as_of=10&known=12", [row(2, via=("root",), overdue=True)],
                          totals(10, 1, 1350, overdue=1))
        for known in (13, 14):
            self.assert_views(f"?as_of=10&known={known}",
                              [row(2, via=("root",), overdue=True, exploited=True)],
                              totals(10, 1, 13500, overdue=1, exploited=1))
        self.assert_views("?as_of=14&known=14", [], totals(14, 0, 0))
        for query in ("?as_of=10&known=16", "?as_of=10"):
            self.assert_views(query, [row(2, package=later_version, overdue=True, exploited=True)],
                              totals(10, 1, 13500, overdue=1, exploited=1))
        self.assert_views("", [row(2, package=later_version, fix_by=92, exploited=True)],
                          totals(16, 1, 3250, exploited=1))
        self.assert_views("?as_of=8&known=13", [row(2, via=("root",), fix_by=32)], totals(8, 1, 225))

    def test_current_credentials_filters_and_pages_use_reconstructed_rows(self):
        cfg = config()
        cfg["deployments"].extend([
            {**cfg["deployments"][0], "deployment_id": "other", "team_id": "beta", "criticality": 1},
            {**cfg["deployments"][0], "deployment_id": "edge", "criticality": 2},
        ])
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
        self.post(release(1), 201)
        self.post(release(1, WREN), 201)
        for aid, eco in (("Z", "plain"), ("W", "wren"), ("A", "plain")):
            self.post(self.publish(aid=aid, eco=eco), 201)
        self.post(scan(2, WREN, deployment="other"), 200)
        self.post(scan(2, VULNERABLE, deployment="edge"), 200)
        self.post(scan(2, VULNERABLE, WREN), 200)
        self.post(("/tokens", {"team_id": "alpha", "token": "new-team-a", "day": 5}, "ops", "k"), 200)
        self.post(scan(4), 200)

        def page(params="", token="ops", *, known=True):
            path = "/exposures?as_of=4" + ("&known=4" if known else "") + params
            result = self.get(path, token)
            return [(r["deployment_id"], r["advisory_id"]) for r in result["exposures"]], result["has_more"]

        fleet = [("dep", "A"), ("dep", "W"), ("dep", "Z"), ("edge", "A"), ("edge", "Z"), ("other", "W")]
        self.assertEqual(page(), (fleet, False))
        self.assertEqual(page(token="new-team-a"), (fleet[:-1], False))
        self.assertEqual(page(token="team-b"), (fleet[-1:], False))
        self.assertEqual(page("&deployment_id=dep&ecosystem=plain&limit=1", "new-team-a"), (fleet[:1], True))
        self.assertEqual(page("&deployment_id=dep&ecosystem=wren", "new-team-a"), (fleet[1:2], False))
        self.assertEqual(page("&ecosystem=plain&after=dep/A&limit=2"), (fleet[2:4], True))
        self.assertEqual(page("&ecosystem=plain&after=dep/A&limit=2", known=False), (fleet[3:5], False))
        self.assertEqual(page("&ecosystem=plain&after=edge/A&limit=2"), (fleet[4:5], False))
        self.assertEqual(page("&ecosystem=plain&after=edge/Z"), ([], False))
        path = "/exposures?as_of=4&known=4"
        self.error(path + "&deployment_id=missing", 404, "not_found")
        self.error(path + "&deployment_id=other", 404, "not_found", token="new-team-a")
        self.error(path, 401, "unauthenticated", token="team-a")
        self.error("/exposures?known=bad", 403, "forbidden", token="feed")
        self.error("/summary?as_of=4&known=4", 403, "forbidden", token="new-team-a")
        self.error("/summary?known=bad", 401, "unauthenticated", token="team-a")
        self.assertEqual(self.get("/summary?as_of=4&known=4"), totals(4, 6, 1800))

    def test_legacy_floor_and_same_day_baseline_survive_restart_and_transfer(self):
        old = self.stage3_client()
        self.post(release(1, key="legacy-release"), 201, old)
        self.post(self.publish(2, key="legacy-publish"), 201, old)
        self.post(scan(3, VULNERABLE, key="legacy-scan"), 200, old)
        self.post(("/advisories/ADV/exploited", {"day": 5}, "feed", "legacy-flag"), 200, old)
        self.post(scan(6, key="legacy-close"), 200, old)
        status, legacy = old("GET", "/_test/export")
        self.assertEqual((status, legacy["format"], legacy["day"]), (200, 1, 6))
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        imported = self.export()
        self.assertEqual((imported["known_floor"], imported["history_floor"]), (6, 0))
        for route in ROUTES:
            self.error(route + "?as_of=5&known=5", 422, "validation_failed", "Invalid known")
            status, expected = old("GET", route + "?as_of=5", token="ops")
            if route == "/exposures":
                for exposure in expected["exposures"]:
                    exposure["accepted_until"] = None
            self.assertEqual((status, expected), (200, self.get(route + "?as_of=5&known=6")))
        self.assert_views("?as_of=6&known=6", [], totals(6, 0, 0))
        self.post(scan(6, VULNERABLE, key="native-on-floor"), 200)
        self.advance(8)
        self.post(scan(6, key="native-after-cutoff"), 200)
        self.assert_views("?as_of=6&known=6", [row(6, exploited=True)], totals(6, 1, 4500, exploited=1))
        self.assert_views("?as_of=6&known=8", [], totals(6, 0, 0))
        self.assert_views("?as_of=6", [], totals(6, 0, 0))
        self.assert_views("?as_of=5&known=6", [row(3, exploited=True)], totals(5, 1, 4500, exploited=1))
        self.assert_views("?as_of=5", [row(3, exploited=True)], totals(5, 1, 4500, exploited=1))
        self.assert_views("?as_of=3&known=6", [row(3)], totals(3, 1, 450))
        self.assert_views("?as_of=3", [row(3)], totals(3, 1, 450))
        document = self.export()
        self.assertEqual(document["format"], 2)
        self.assertEqual(document["baseline"], imported["baseline"])
        inherited = imported["baseline"]["history_count"]
        self.assertEqual(document["history"][:inherited], legacy["history"])
        self.assertEqual([m["day"] for m in document["moments"]], [6, 8, 6])

        queries = ("?as_of=3", "?as_of=3&known=6", "?as_of=5", "?as_of=5&known=6",
                   "?as_of=5&known=5", "?as_of=6&known=6", "?as_of=6&known=8", "?as_of=6")
        expected = self.capture_reads(queries)
        for transition in (self.reopen, lambda: self.transfer(document)):
            transition()
            self.assertEqual(self.export(), document)
            self.assertEqual(self.capture_reads(queries), expected)
            for route in ROUTES:
                self.error(route + "?as_of=5&known=5", 422, "validation_failed", "Invalid known")
