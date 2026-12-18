"""4C2b2: HTTP admission, effective images, and atomic scan publication."""
import copy
import json
import unittest
from unittest.mock import patch

from exposure_service.mutations import commit_mutation
from tests import test_s1b_mutations as mutations
from tests import test_s4_c2a_moments as moments
from tests.test_foundation import config


VULNERABLE = {"package": "pkg", "version": "1.0.0", "ecosystem": "plain"}
FIXED = {**VULNERABLE, "version": "2.0.0"}
UNKNOWN = {**VULNERABLE, "version": "9.0.0"}
DEP_PATH = "/deployments/dep"


def release(day, package=VULNERABLE, key="k"):
    return "/releases", {**package, "day": day}, "feed", key


def scan(day, *packages, deployment="dep", key="k"):
    return f"/deployments/{deployment}/scans", {"day": day, "packages": list(packages)}, "scanner", key


def replay_key(role, key):
    return json.dumps([[role, None], key], separators=(",", ":"))


class LateScanTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req
    post = moments.DurableMomentTests.post
    export = moments.DurableMomentTests.export
    reopen = moments.DurableMomentTests.reopen
    transfer = moments.DurableMomentTests.transfer
    stage3_client = moments.DurableMomentTests.stage3_client

    def publish(self, day, key="k"):
        return "/advisories", {"advisory_id": "ADV", "package": "pkg", "day": day,
                               "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                               "severity": 90, "likelihood": 100}, "feed", key

    def advance(self, day):
        self.post(release(day, {**VULNERABLE, "package": f"clock-{day}"}), 201)

    def get(self, path, day=None, raw=False):
        suffix = "" if day is None else f"?as_of={day}"
        status, body = self.req("GET", path + suffix, token="ops", raw_response=raw)
        self.assertEqual(status, 200, body)
        return body

    def views(self, *days, paths=(DEP_PATH, "/exposures", "/summary")):
        return tuple(self.get(path, day, raw=True) for day in days for path in paths)

    def assert_error(self, response, code):
        self.assertEqual(json.loads(response[1])["error"]["code"], code)

    def assert_only_refusal(self, before, request, code):
        response = self.post(request, 409)
        self.assert_error(response, code)
        after = self.export()
        key = replay_key(*request[2:])
        self.assertEqual(after["idempotency"].pop(key)["response"],
                         {"status": 409, "body": response[1].decode()})
        self.assertEqual(after, before)
        return response

    def assert_replays(self, requests, responses):
        before = self.export()
        disk = self.store.path.read_bytes()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            for request, response in zip(requests, responses):
                self.assertEqual(self.post(request, response[0]), response)
        replace.assert_not_called()
        self.assertEqual(self.export(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_inclusive_window_and_retry_precedence(self):
        self.post(release(1), 201)
        self.post(scan(4, VULNERABLE), 200)
        self.advance(20)
        request = scan(6, key="fourteen-days")
        accepted = self.post(request, 200)
        state = self.export()
        self.assertEqual(state["day"], 20)
        self.assertEqual(state["moments"][-1]["day"], 6)
        self.assertEqual(self.get(DEP_PATH)["deployment"]["last_scan_day"], 6)
        self.assert_only_refusal(state, scan(5, UNKNOWN, key="fifteen-days"), "stale_time")
        self.assert_only_refusal(self.export(), release(19, FIXED, key="stale-release"), "stale_time")

        self.advance(21)
        before = self.export()
        disk = self.store.path.read_bytes()
        path, body, token, key = request
        bad_body = {**body, "day": True}
        cases = [
            (("/deployments/missing/scans", bad_body, "invalid-token", key), 401, "unauthenticated"),
            (("/deployments/missing/scans", bad_body, "feed", key), 403, "forbidden"),
            (("/deployments/missing/scans", bad_body, token, key), 404, "not_found"),
            ((path, bad_body, token, key), 422, "validation_failed"),
            (scan(6, UNKNOWN, key=key), 409, "idempotency_key_reuse"),
        ]
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            for attempt, status, code in cases:
                with self.subTest(code=code):
                    self.assert_error(self.post(attempt, status), code)
            self.assertEqual(self.post(request, 200), accepted)
        replace.assert_not_called()
        self.assertEqual(self.export(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_releases_must_exist_at_the_effective_moment(self):
        wren = {"package": "lib", "version": "1.2.0+release", "ecosystem": "wren"}
        alias = {**wren, "version": "1.2.0+scan"}
        later = {**wren, "version": "2.0.0"}
        self.post(release(4, {**wren, "version": "1.2.0", "ecosystem": "plain"}), 201)
        self.post(release(5, wren), 201)
        self.post(("/yanks", {**wren, "day": 5}, "feed", "yank"), 200)
        self.post(release(8, later), 201)
        views = self.views(4, 5, None)
        future_release = scan(5, later, key="release-not-yet-effective")
        self.assertIn("wren/lib@2.0.0", self.export()["releases"])
        refusal = self.assert_only_refusal(self.export(), future_release, "unknown_release")
        self.assert_only_refusal(self.export(), scan(4, alias, key="wrong-ecosystem"), "unknown_release")
        self.assertEqual(self.views(4, 5, None), views)

        response = self.post(scan(5, alias), 200)
        self.assertEqual(response[1], self.get(DEP_PATH, raw=True))
        self.assertEqual(self.get(DEP_PATH, 4)["deployment"]["packages"], [])
        self.assertEqual(self.get(DEP_PATH, 5)["deployment"]["packages"], [alias])
        state = self.export()
        snapshot = state["history"][3]["state"]
        self.assertEqual(snapshot["day"], 5)
        self.assertTrue(snapshot["releases"]["wren/lib@1.2.0+release"]["yanked"])
        self.assertNotIn("wren/lib@2.0.0", snapshot["releases"])
        self.assertEqual(state["day"], 8)
        self.advance(20)
        self.assert_replays([future_release], [refusal])

    def assert_summary(self, day, *, count, risk, overdue=0, evaluation_day=None):
        self.assertEqual(self.get("/summary", day), {
            "day": day if evaluation_day is None else evaluation_day,
            "open_exposures": count, "risk": risk, "overdue": overdue, "exploited_open": 0,
        })

    def assert_open(self, day, *lifetimes):
        expected = [{**VULNERABLE, "deployment_id": dep, "advisory_id": "ADV",
                     "opened_day": opened, "fix_by": deadline, "via": ["pkg"],
                     "overdue": overdue, "exploited": False, "accepted_until": None}
                    for dep, opened, deadline, overdue in lifetimes]
        self.assertEqual(self.get("/exposures", day), {"exposures": expected, "has_more": False})

    def test_http_views_with_two_late_insertions_and_reordered_import(self):
        cfg = config()
        cfg["deployments"].append({**cfg["deployments"][0], "deployment_id": "other", "criticality": 2})
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
        self.post(release(1), 201)
        self.post(release(1, FIXED), 201)
        self.post(self.publish(1), 201)
        self.post(scan(2, VULNERABLE), 200)
        self.post(scan(2, VULNERABLE, deployment="other"), 200)
        self.post((DEP_PATH + "/changes", {"day": 4, "criticality": 4}, "ops", "change"), 200)
        self.post(scan(4, VULNERABLE), 200)
        self.post(scan(8, VULNERABLE), 200)
        self.post(("/advisories/ADV/amendments", {"day": 10, "severity": 70}, "feed", "amend"), 200)

        early = self.views(2, 3)
        later_deployment = self.get(DEP_PATH, raw=True)
        other = self.views(2, 4, 8, 10, None, paths=("/deployments/other",))
        self.assert_open(8, ("dep", 2, 9, False), ("other", 2, 9, False))
        clean = scan(4, key="late-clean")
        first = self.post(clean, 200)
        self.assertEqual(first[1], self.get(DEP_PATH, raw=True))
        self.assertEqual(first[1], later_deployment)
        self.assertEqual(json.loads(first[1])["deployment"]["last_scan_day"], 8)
        self.assertEqual(json.loads(first[1])["deployment"]["packages"], [VULNERABLE])
        self.assertEqual(self.views(2, 3), early)
        self.assertEqual(self.views(2, 4, 8, 10, None, paths=("/deployments/other",)), other)
        for day in (4, 7):
            deployment = self.get(DEP_PATH, day)["deployment"]
            self.assertEqual((deployment["last_scan_day"], deployment["packages"], deployment["criticality"]),
                             (4, [], 4))
            self.assert_open(day, ("other", 2, 9, False))
            self.assert_summary(day, count=1, risk=180)
        self.assert_summary(3, count=2, risk=630)
        self.assert_open(8, ("dep", 8, 15, False), ("other", 2, 9, False))
        self.assert_summary(8, count=2, risk=540)
        self.assert_open(9, ("dep", 8, 15, False), ("other", 2, 9, False))
        self.assert_summary(9, count=2, risk=540)
        self.assert_open(10, ("dep", 8, 38, False), ("other", 2, 32, False))
        self.assert_summary(10, count=2, risk=420)
        self.assertEqual(self.views(None), self.views(10))

        after_first = self.export()
        unchanged = self.views(4, 7, 8, 9, 10, None)
        # Reverse the order across days while preserving ties. The insertion
        # slot and both predecessor/suffix original indices now differ.
        after_first["history"].sort(key=lambda image: -image["day"])
        self.assertEqual(self.req("POST", "/_test/import", after_first), (204, None))
        self.assertEqual(self.export(), after_first)
        self.assertEqual(self.views(4, 7, 8, 9, 10, None), unchanged)
        second = self.post(scan(3, FIXED, key="insert-before-late-clean"), 200)
        self.assertEqual(second[1], later_deployment)
        self.assertEqual(self.views(2), early[:3])
        self.assertEqual(self.get(DEP_PATH, 3)["deployment"]["packages"], [FIXED])
        self.assert_open(3, ("other", 2, 9, False))
        self.assert_summary(3, count=1, risk=180)
        # In particular, day 4 still uses the first late scan's empty request,
        # not the vulnerable day-8 scan described in that POST's cached body.
        self.assertEqual(self.views(4, 7, 8, 9, 10, None), unchanged)
        state = self.export()
        self.assertEqual(state["moments"][:-1], after_first["moments"])
        self.assertEqual(state["moments"][-1]["day"], 3)
        self.reopen()
        self.assertEqual(self.export(), state)
        self.assert_replays([clean], [first])

    def test_atomic_images_and_effective_replay_prefixes(self):
        self.post(scan(1, UNKNOWN, key="before-any-success"), 409)
        self.post(release(1), 201)
        self.post(release(1, FIXED), 201)
        self.post(self.publish(2), 201)
        self.post(scan(3, VULNERABLE), 200)
        self.post(scan(3, UNKNOWN, key="after-predecessor"), 409)
        self.post((DEP_PATH + "/changes", {"day": 6, "criticality": 2}, "ops", "change"), 200)
        self.post(scan(7, VULNERABLE), 200)
        self.post(scan(7, UNKNOWN, key="live-only"), 409)
        before = self.export()

        request_package = {k: v for k, v in FIXED.items() if k != "ecosystem"}
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            result = self.post(scan(4, request_package, key="one-late-success"), 200)
        replace.assert_called_once()
        actual = self.export()
        key = replay_key("scanner", "one-late-success")
        new_record = {
            "request": {"path": DEP_PATH + "/scans", "body": {"day": 4, "packages": [FIXED]}},
            "response": {"status": 200, "body": result[1].decode()},
        }
        expected = copy.deepcopy(before)
        expected["idempotency"][key] = new_record
        expected["moments"].append({"day": 4, "position": 6, "replay_key": key})
        previous = expected["history"][3]["state"]
        inserted = copy.deepcopy(previous)
        inserted["day"] = 4
        inserted["idempotency"][key] = new_record
        installed = {"packages": [FIXED], "last_scan_day": 4}
        inserted["scans"]["dep"] = installed
        inserted["exposures"] = {}
        day6, day7 = (entry["state"] for entry in expected["history"][4:])
        day6["scans"]["dep"] = installed
        day6["exposures"] = {}
        for image in (day6, day7):
            image["idempotency"][key] = new_record
        for image in (day7, expected):
            image["exposures"]["dep/ADV"].update(opened_day=7, fix_by=14)
        expected["history"].insert(4, {"day": 4, "state": inserted})
        self.assertEqual([image["day"] for image in actual["history"]], [1, 1, 2, 3, 4, 6, 7])
        for image in actual["history"]:
            day = image["day"]
            self.assertEqual(image["state"]["day"], day)
            replays = image["state"]["idempotency"]
            self.assertIn(replay_key("scanner", "before-any-success"), replays)
            self.assertEqual(replay_key("scanner", "after-predecessor") in replays, day >= 6)
            self.assertNotIn(replay_key("scanner", "live-only"), replays)
        # JSON comparison preserves types as well as cached response strings.
        self.assertEqual(json.dumps(actual, sort_keys=True), json.dumps(expected, sort_keys=True))
        self.assertEqual(self.store.path.read_bytes(), self.req("GET", "/_test/export", raw_response=True)[1])
        views = self.views(3, 4, 6, 7, None)
        for transition in (self.reopen, lambda: self.transfer(actual)):
            transition()
            self.assertEqual(self.export(), actual)
            self.assertEqual(self.views(3, 4, 6, 7, None), views)

    def test_file_replace_failure_leaves_both_images_intact_and_key_can_commit_once(self):
        self.post(release(1), 201)
        self.post(self.publish(1), 201)
        self.post(scan(2, VULNERABLE), 200)
        self.post(scan(6, VULNERABLE), 200)
        before = self.export()
        disk = self.store.path.read_bytes()
        live = self.store.state
        late = scan(4, key="try-again")

        def fail_replace(*args):
            self.assertIs(self.store.state, live)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), disk)
            raise OSError("injected before replacing the state file")

        with patch("exposure_service.store.os.replace", side_effect=fail_replace) as replace:
            self.assert_error(self.post(late, 500), "storage_error")
        replace.assert_called_once()
        self.assertEqual(self.export(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        accepted = self.post(late, 200)
        after = self.export()
        key = replay_key("scanner", "try-again")
        self.assertEqual(after["day"], 6)
        self.assertEqual(after["moments"], before["moments"] + [{"day": 4, "position": 4, "replay_key": key}])
        self.assertEqual(after["idempotency"].keys() - before["idempotency"].keys(), {key})
        self.assertEqual([entry["day"] for entry in after["history"]], [1, 1, 2, 4, 6])
        self.assert_open(4)
        self.assert_open(None, ("dep", 6, 13, False))
        self.assert_replays([late], [accepted])

    def test_existing_plan_and_replays_are_immutable_but_fresh_plan_uses_late_scan(self):
        cfg = config()
        cfg["deployments"][0]["windows"] = list(range(7))
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
        self.post(release(1), 201)
        self.post(release(1, FIXED), 201)
        self.post(self.publish(1), 201)
        initial_scan = scan(2, VULNERABLE, key="old-scan")
        refusal = scan(3, UNKNOWN, key="old-refusal")
        plan = "/plans", {"day": 6, "slots": 1}, "ops", "old-plan"
        requests = [initial_scan, refusal, plan]
        recorded = [self.post(request, status) for request, status in zip(requests, (200, 409, 201))]
        upgrade = [{"deployment_id": "dep", **FIXED}]
        self.assertEqual(json.loads(recorded[-1][1])["plan"]["upgrades"], upgrade)
        before = self.export()
        fresh = "/plans", {"day": 7, "slots": 1}, "ops", "fresh-plan"
        control = self.post(fresh, 201)
        self.assertEqual(json.loads(control[1])["plan"]["upgrades"], upgrade)
        self.assertEqual(self.req("POST", "/_test/import", before), (204, None))

        with (patch("exposure_service.http.select_upgrades", side_effect=AssertionError("replanned")),
              patch("exposure_service.planning.select_upgrades", side_effect=AssertionError("replanned")),
              patch("exposure_service.http.commit_mutation", wraps=commit_mutation) as commit):
            inserted = self.post(scan(4, key="clean-with-no-later-scan"), 200)
        commit.assert_called_once()
        self.assertEqual(inserted[1], self.get(DEP_PATH, raw=True))
        deployment = json.loads(inserted[1])["deployment"]
        self.assertEqual((deployment["last_scan_day"], deployment["packages"]), (4, []))
        self.assert_summary(None, evaluation_day=6, count=0, risk=0)
        self.assert_open(6)  # The stored day-6 plan would now have no work.
        self.assertEqual(self.get(DEP_PATH, 3)["deployment"]["packages"], [VULNERABLE])
        after = self.export()
        self.assertEqual(after["plans"], before["plans"])
        self.assertEqual(after["history"][-1]["state"]["plans"], before["plans"])
        self.assertEqual(after["day"], 6)
        self.assert_replays(requests, recorded)
        for transition in (self.reopen, lambda: self.transfer(after)):
            transition()
            self.assertEqual(self.export(), after)
            self.assert_replays(requests, recorded)
        self.assertEqual(json.loads(self.post(fresh, 201)[1])["plan"]["upgrades"], [])

    def test_stage3_floor_and_earlier_views_survive_restart_and_transfer(self):
        old = self.stage3_client()
        change = DEP_PATH + "/changes", {"day": 6, "criticality": 2}, "ops", "legacy-change"
        requests = [release(1, key="legacy-release"), self.publish(2, key="legacy-advisory"),
                    scan(3, VULNERABLE, key="legacy-scan"), scan(4, UNKNOWN, key="legacy-refusal"), change]
        recorded = [self.post(request, status, old) for request, status in
                    zip(requests, (201, 201, 200, 409, 200))]
        status, legacy = old("GET", "/_test/export")
        self.assertEqual((status, legacy["format"], legacy["day"]), (200, 1, 6))
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        imported = self.export()
        self.assertEqual(imported["history"], legacy["history"])
        self.assertEqual(imported["idempotency"], legacy["idempotency"])
        early = self.views(3, 5)
        self.assert_open(5, ("dep", 3, 10, False))
        self.advance(10)
        below_floor = scan(5, key="before-import-floor")
        refused = self.assert_only_refusal(self.export(), below_floor, "stale_time")
        at_floor = scan(6, key="at-import-floor")
        accepted = self.post(at_floor, 200)
        self.assertEqual(accepted[1], self.get(DEP_PATH, raw=True))
        deployment = self.get(DEP_PATH, 6)["deployment"]
        self.assertEqual((deployment["criticality"], deployment["last_scan_day"], deployment["packages"]),
                         (2, 6, []))
        self.assert_open(6)
        self.assertEqual(self.views(3, 5), early)
        after = self.export()
        inherited_count = imported["baseline"]["history_count"]
        self.assertEqual(after["history"][:inherited_count], legacy["history"])
        self.assertEqual(after["baseline"], imported["baseline"])
        self.assertEqual([image["day"] for image in after["history"][inherited_count:]], [6, 10])
        self.assertEqual([moment["day"] for moment in after["moments"]], [10, 6])
        self.assertEqual((after["scan_floor"], after["known_floor"], after["history_floor"]), (6, 6, 0))
        self.assertEqual({key: after["idempotency"][key] for key in legacy["idempotency"]},
                         legacy["idempotency"])
        insertion_keys = after["history"][inherited_count]["state"]["idempotency"].keys()
        self.assertEqual(insertion_keys - legacy["idempotency"].keys(), {replay_key("scanner", "at-import-floor")})
        views = self.views(3, 5, 6, None)
        for key, transition in (("restart", self.reopen), ("transfer", lambda: self.transfer(after))):
            transition()
            self.assertEqual(self.export(), after)
            self.assertEqual(self.views(3, 5, 6, None), views)
            self.assert_replays(requests + [below_floor, at_floor], recorded + [refused, accepted])
            self.assert_only_refusal(after, scan(5, key=f"{key}-floor"), "stale_time")
