"""Effective-order domain projection, independent of late-scan admission."""
import copy
import json
import unittest
from unittest.mock import patch

from exposure_service.projection import project_scan
from exposure_service.reads import deployment_object, state_at
from tests import test_s1b_mutations as mutations
from tests import test_s4_c2a_moments as moments
from tests.test_foundation import config


VULNERABLE = {"package": "pkg", "ecosystem": "plain", "version": "1.0.0"}
FIXED = {**VULNERABLE, "version": "2.0.0"}
SCAN_PATH = "/deployments/dep/scans"


def report(day, *packages):
    return {"day": day, "packages": [dict(package) for package in packages]}


class ScanProjectionTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req
    stage3_client = moments.DurableMomentTests.stage3_client

    def post(self, path, body, token, status, *, key="k", client=None, raw=False):
        send = self.req if client is None else client
        result = send("POST", path, body, token, key, raw_response=raw)
        self.assertEqual(result[0], status, result)
        return result

    def export(self):
        status, state = self.req("GET", "/_test/export")
        self.assertEqual(status, 200)
        return state

    def release(self, day, package=VULNERABLE, **options):
        self.post("/releases", {**package, "day": day}, "feed", 201, **options)

    def publish(self, day, **options):
        self.post("/advisories", {"day": day, "advisory_id": "ADV", "package": "pkg",
                                 "severity": 90, "likelihood": 100,
                                 "ranges": [{"introduced": None, "fixed": "2.0.0"}]},
                  "feed", 201, **options)

    def scan(self, day, *packages, deployment_id="dep", **options):
        self.post(f"/deployments/{deployment_id}/scans", report(day, *packages),
                  "scanner", 200, **options)

    def change(self, day, deployment_id="dep"):
        self.post(f"/deployments/{deployment_id}/changes", {"day": day, "criticality": 2},
                  "ops", 200)

    def amend(self, day, **fields):
        self.post("/advisories/ADV/amendments", {"day": day, **fields}, "feed", 200)

    def assert_view(self, view, scan_day, packages, opened=None, fix_by=None):
        self.assertEqual(view.scan, {"packages": list(packages), "last_scan_day": scan_day})
        exposures = {} if opened is None else {"dep/ADV": {
            "deployment_id": "dep", "advisory_id": "ADV", "opened_day": opened, "fix_by": fix_by,
        }}
        self.assertEqual(view.exposures, exposures)

    def test_same_day_insertion_with_an_existing_late_scan(self):
        self.release(1)
        self.release(1, FIXED)
        self.publish(2)
        self.scan(4, VULNERABLE)
        self.change(4)
        self.scan(5, FIXED)
        self.change(6)
        self.scan(7, VULNERABLE)
        fixture = self.export()
        # Model the day-5 scan arriving after day 7. Its successful response
        # describes the current deployment, but its report is the day-5 input.
        accepted = fixture["moments"]
        latest_key = accepted[-1]["replay_key"]
        late = accepted.pop(5)
        accepted.append(late)
        for position, moment in enumerate(accepted):
            moment["position"] = position
        late_key = late["replay_key"]
        for image in [fixture, *(entry["state"] for entry in fixture["history"])]:
            if late_key in image["idempotency"]:
                image["idempotency"][late_key]["response"] = copy.deepcopy(
                    fixture["idempotency"][latest_key]["response"])
        self.assertEqual(self.req("POST", "/_test/import", fixture), (204, None))
        state = self.export()
        self.assertEqual([m["day"] for m in state["moments"]], [1, 1, 2, 4, 4, 6, 7, 5])
        self.assertEqual(json.loads(state["idempotency"][late_key]["response"]["body"])
                         ["deployment"]["last_scan_day"], 7)

        result = project_scan(state, "dep", report(4))

        self.assertEqual((result.insertion_index, result.previous_history_index), (5, 4))
        self.assertEqual(deployment_object(state["history"][4]["state"], "dep")["criticality"], 2)
        self.assert_view(result.inserted, 4, [])
        self.assertEqual([index for index, _ in result.later], [5, 6, 7])
        self.assert_view(result.later[0][1], 5, [FIXED])
        self.assert_view(result.later[1][1], 5, [FIXED])
        self.assert_view(result.later[2][1], 7, [VULNERABLE], 7, 14)
        self.assert_view(result.current, 7, [VULNERABLE], 7, 14)
        self.assertEqual(result.highest_day, 7)

    def test_late_clean_report_matches_effective_order_control(self):
        cfg = config()
        cfg["deployments"].append({**cfg["deployments"][0], "deployment_id": "other"})

        def timeline(insert_clean):
            self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
            self.release(1)
            self.publish(1)
            self.scan(2, VULNERABLE)
            self.scan(2, VULNERABLE, deployment_id="other")
            if insert_clean:
                self.scan(3)
            self.change(4, "other")
            self.scan(5, VULNERABLE)
            self.amend(6, severity=80)
            return self.export()

        state = timeline(False)
        control = timeline(True)
        result = project_scan(state, "dep", report(3))

        self.assertEqual((result.insertion_index, result.previous_history_index), (4, 3))
        self.assertEqual([index for index, _ in result.later], [4, 5, 6])
        for index, view in [(3, result.inserted), *result.later]:
            with self.subTest(control_index=index + 1):
                expected = control["history"][index + 1]["state"]
                original = state["history"][index]["state"]
                self.assertEqual(view.scan, expected["scans"]["dep"])
                self.assertEqual(view.exposures, {key: life for key, life in expected["exposures"].items()
                                                 if life["deployment_id"] == "dep"})
                self.assertEqual(original["scans"]["other"], expected["scans"]["other"])
                self.assertEqual(original["exposures"]["other/ADV"], expected["exposures"]["other/ADV"])
        self.assert_view(result.later[0][1], 3, [])
        self.assert_view(result.later[1][1], 5, [VULNERABLE], 5, 12)
        self.assert_view(result.current, 5, [VULNERABLE], 5, 35)
        self.assertEqual(state["exposures"]["dep/ADV"]["opened_day"], 2)
        self.assertEqual(result.current.scan, state["scans"]["dep"])
        self.assertEqual(result.highest_day, 6)

    def test_same_day_interruption_and_range_revisions(self):
        self.release(1)
        self.publish(1)
        self.scan(2, VULNERABLE)
        self.scan(5)
        self.amend(5, severity=80)
        self.scan(5, VULNERABLE)
        self.amend(6, ranges=[{"introduced": None, "fixed": "1.0.0"}])
        self.amend(7, ranges=[{"introduced": None, "fixed": "2.0.0"}])
        self.post("/advisories/ADV/withdrawal", {"day": 7}, "feed", 200)

        result = project_scan(self.export(), "dep", report(4, VULNERABLE))

        self.assert_view(result.inserted, 4, [VULNERABLE], 2, 9)
        self.assertEqual([index for index, _ in result.later], [3, 4, 5, 6, 7, 8])
        expected = [([], None, None), ([], None, None), ([VULNERABLE], 5, 35),
                    ([VULNERABLE], None, None), ([VULNERABLE], 7, 37),
                    ([VULNERABLE], None, None)]
        for (index, view), (packages, opened, fix_by) in zip(result.later, expected):
            with self.subTest(history_index=index):
                self.assert_view(view, 5, packages, opened, fix_by)
        self.assert_view(result.current, 5, [VULNERABLE])

    def test_scan_is_current_without_a_later_scan_for_its_deployment(self):
        self.release(1)
        self.release(1, FIXED)
        self.scan(2, FIXED)
        self.publish(4)
        self.change(6)

        result = project_scan(self.export(), "dep", report(3, VULNERABLE))

        self.assert_view(result.inserted, 3, [VULNERABLE])
        self.assertEqual([index for index, _ in result.later], [3, 4])
        self.assert_view(result.later[0][1], 3, [VULNERABLE], 4, 11)
        self.assert_view(result.current, 3, [VULNERABLE], 4, 11)
        self.assertEqual(result.highest_day, 6)

    def test_first_native_scan_on_legacy_baseline_preserves_inherited_lifetime(self):
        old = self.stage3_client()
        self.release(1, client=old, key="old-release")
        self.scan(2, VULNERABLE, client=old, key="old-scan")
        self.publish(3, client=old, key="old-advisory")
        self.post("/deployments/dep/changes", {"day": 6, "criticality": 2, "windows": [2, 5]},
                  "ops", 200, client=old, key="old-config")
        status, legacy = old("GET", "/_test/export")
        self.assertEqual((status, legacy["format"], legacy["day"]), (200, 1, 6))
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        imported = self.export()
        self.amend(8, severity=80)
        with_suffix = self.export()
        count = len(legacy["history"])

        for state in (imported, with_suffix):
            with self.subTest(highest_day=state["day"]):
                baseline = copy.deepcopy(state["baseline"])
                self.assertEqual(baseline["history_count"], count)
                result = project_scan(state, "dep", report(6, VULNERABLE))
                self.assertEqual((result.insertion_index, result.previous_history_index), (count, None))
                self.assertEqual(result.highest_day, state["day"])
                self.assert_view(result.inserted, 6, [VULNERABLE], 3, 10)
                inserted_image = {**baseline["state"], "scans": {"dep": result.inserted.scan}}
                self.assertEqual(deployment_object(inserted_image, "dep"), {
                    "deployment_id": "dep", "team_id": "alpha", "criticality": 2, "windows": [2, 5],
                    "packages": [VULNERABLE], "last_scan_day": 6,
                })
                self.assertEqual(state["baseline"], baseline)
                self.assertEqual(state["history"][:count], legacy["history"])
                self.assertEqual(state_at(state, 3), legacy["history"][2]["state"])
        self.assertEqual(project_scan(imported, "dep", report(6, VULNERABLE)).later, ())
        self.assertEqual([index for index, _ in result.later], [count])
        self.assert_view(result.current, 6, [VULNERABLE], 3, 33)

    def test_projection_isolated_from_replay_records_and_plans(self):
        self.release(1)
        self.release(1, FIXED)
        self.publish(1)
        self.scan(2, VULNERABLE)
        unknown = report(4, {**VULNERABLE, "version": "9.0.0"})
        refused = self.post(SCAN_PATH, unknown, "scanner", 409, key="unreleased", raw=True)
        self.assertEqual(json.loads(refused[1])["error"]["code"], "unknown_release")
        plan_body = {"day": 6, "slots": 1}
        plan = self.post("/plans", plan_body, "ops", 201, key="plan", raw=True)
        self.assertEqual(json.loads(plan[1])["plan"]["upgrades"], [{"deployment_id": "dep", **FIXED}])
        self.scan(7, VULNERABLE)
        state = self.export()
        before = json.dumps(state)
        disk = self.store.path.read_bytes()
        proposed = report(3, FIXED)

        with (patch("exposure_service.http.select_upgrades", side_effect=AssertionError("replanned")),
              patch("exposure_service.planning.select_upgrades", side_effect=AssertionError("replanned")),
              patch("exposure_service.http.commit_mutation", side_effect=AssertionError("resubmitted"))):
            result = project_scan(state, "dep", proposed)

        self.assertEqual(len(result.later), 2)  # the plan and later scan, no refusal moment
        self.assert_view(result.later[0][1], 3, [FIXED])  # that plan would now find no open exposure
        self.assert_view(result.current, 7, [VULNERABLE], 7, 14)
        result.inserted.scan["packages"][0]["version"] = "99.0.0"
        result.later[0][1].scan["packages"].clear()
        result.later[1][1].scan["packages"][0]["version"] = "99.0.0"
        result.later[1][1].exposures["dep/ADV"]["opened_day"] = 0
        self.assert_view(result.current, 7, [VULNERABLE], 7, 14)
        self.assertEqual(proposed, report(3, FIXED))
        self.assertEqual(json.dumps(state), before)
        self.assertEqual(self.post("/plans", plan_body, "ops", 201, key="plan", raw=True), plan)
        self.assertEqual(self.post(SCAN_PATH, unknown, "scanner", 409, key="unreleased", raw=True), refused)
        self.assertEqual(self.export(), state)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.release(18, {**VULNERABLE, "version": "3.0.0"})
        _, response = self.post(SCAN_PATH, proposed, "scanner", 409, key="still-stale")
        self.assertEqual(response["error"]["code"], "stale_time")
