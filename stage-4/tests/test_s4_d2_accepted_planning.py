"""4D2: accepted-risk planning objectives and advisory-only plans."""
import copy
import json
import unittest
from unittest.mock import patch

from exposure_service import planning
from tests import test_s1b_mutations as mutations
from tests import test_s4_c2a_moments as moments
from tests.test_foundation import config
from tests.test_s1d_planning import deployment, fixture, scan as install_scan
from tests.test_s3_3d1b_planning import FIX, LATER, OLD, installed, req, risk, row, target
from tests.test_s4_c2b2_late_scans import DEP_PATH, FIXED, VULNERABLE, release, scan
from tests.test_s4_d1_acceptances import acceptance


def accept_pair(state, aid, until=0, did="dep"):
    state.setdefault("acceptances", {}).setdefault(f"{did}/{aid}", []).append({
        "deployment_id": did, "advisory_id": aid, "from": 0, "until": until,
    })


def band(low, high):
    return {"introduced": low, "fixed": high}


def dependency_fixture(*deployments):
    state = fixture([deployment(did) for did in deployments])
    # Upgrading only app would violate an outgoing requirement; upgrading
    # only helper would violate the unchanged app's incoming constraint.
    target(state, "app", OLD, req("helper", None, FIX))
    target(state, "app", FIX, req("helper"))
    target(state, "helper", OLD)
    target(state, "helper", FIX)
    risk(state, "app", "APP")
    risk(state, "helper", "HELPER", severity=60)
    for did in deployments:
        installed(state, "helper", "app", did=did)
    return state


class AcceptedSelectionTests(unittest.TestCase):
    def test_pair_scope_and_shared_slot(self):
        state = fixture([deployment(did) for did in ("c", "b", "a")])
        for version in (OLD, FIX):
            target(state, "pkg", version, eco="wren")
        risk(state, "pkg", "RISK", eco="wren")
        for did in ("a", "b", "c"):
            installed(state, "pkg", did=did, eco="wren")
        accept_pair(state, "RISK", did="a")
        # b and c share a single slot, but a may not join even at no cost.
        self.assertEqual(planning.select_upgrades(state, 0, 1),
                         [row("pkg", did=did, eco="wren") for did in ("b", "c")])

    def test_accepted_open_pair_does_not_score_or_count_after_expiry_in_lookahead(self):
        for severity in (0, 90):
            with self.subTest(severity=severity):
                state = fixture([deployment(windows=[0])])
                for version in (OLD, FIX, LATER):
                    target(state, "pkg", version)
                risk(state, "pkg", "UNCOVERED")
                risk(state, "pkg", "ACCEPTED", fixed=LATER, severity=severity)
                installed(state, "pkg")
                # At severity zero only the extra closure count favors LATER.
                self.assertEqual(planning.select_upgrades(state, 0, 1), [row("pkg", LATER)])
                accept_pair(state, "ACCEPTED")
                # FIX leaves ACCEPTED continuously open; it is neither a gain
                # nor a new-exposure penalty, even on days 1-6 of this horizon.
                self.assertEqual(planning.select_upgrades(state, 0, 1), [row("pkg")])

    def test_new_exposure_penalty_uses_plan_day_opening_and_daily_coverage(self):
        for until, expected in ((None, LATER), (18, LATER), (19, FIX), (20, FIX)):
            with self.subTest(until=until):
                state = fixture([deployment(windows=[0])])
                for version in ("0.0.0", OLD, FIX, LATER):
                    target(state, "pkg", version)
                risk(state, "pkg", "REENTRY", ranges=[band(None, OLD), band(FIX, LATER)])
                risk(state, "pkg", "MAIN", ranges=[band(OLD, FIX)])
                risk(state, "pkg", "EXTRA", severity=20,
                     ranges=[band(OLD, FIX), band(LATER, None)])
                install_scan(state, packages=[{**VULNERABLE, "version": "0.0.0"}])
                self.assertEqual(state["exposures"]["dep/REENTRY"]["fix_by"], 7)
                if until is not None:
                    accept_pair(state, "REENTRY", until)
                install_scan(state, packages=[VULNERABLE], day=14)
                state["day"] = 14
                self.assertNotIn("dep/REENTRY", state["exposures"])
                # Both targets close MAIN. FIX also closes EXTRA (7*20), but
                # opens REENTRY (90 per uncovered day, not an overdue 450
                # from its old lifetime). One uncovered day fits; two do not.
                self.assertEqual(planning.select_upgrades(state, 14, 1), [row("pkg", expected)])

    def test_rule_three_rejection_retries_only_uncovered_exposures(self):
        state = fixture([deployment()])
        fourth, fifth = "4.0.0", "5.0.0"
        for version in (OLD, FIX, LATER, fourth):
            target(state, "pkg", version)
        target(state, "pkg", fifth, req("not-installed"))
        risk(state, "pkg", "ACCEPTED", severity=100,
             ranges=[band(None, FIX), band(fourth, fifth)])
        risk(state, "pkg", "HIGH", severity=80, fixed=fourth)
        risk(state, "pkg", "LOW", severity=10,
             ranges=[band(None, LATER), band(fourth, fifth)])
        installed(state, "pkg")
        # 5.0.0 has the most gain but requires a package that isn't installed.
        # Without acceptance, 2.0.0 is the oldest retry for the highest risk.
        self.assertFalse(planning.combined_requirements_hold(state, "dep", [row("pkg", fifth)]))
        self.assertEqual(planning.select_upgrades(state, 0, 1), [row("pkg")])
        accept_pair(state, "ACCEPTED")
        with (patch.object(planning, "_oldest_allowed_retry", wraps=planning._oldest_allowed_retry) as retry,
              patch.object(planning, "_joint_allowed_set", wraps=planning._joint_allowed_set) as joint):
            self.assertEqual(planning.select_upgrades(state, 0, 1), [row("pkg", fourth)])
        retry.assert_called_once()
        self.assertEqual(set(retry.call_args.args[2]), {"HIGH", "LOW"})
        joint.assert_not_called()

    def test_accepted_only_closure_does_not_start_joint_search(self):
        state = dependency_fixture("dep")
        self.assertEqual(planning.select_upgrades(state, 0, 2), [row("app"), row("helper")])
        for aid in ("APP", "HELPER"):
            accept_pair(state, aid)
        with patch.object(planning, "_joint_allowed_set", wraps=planning._joint_allowed_set) as joint:
            self.assertEqual(planning.select_upgrades(state, 0, 2), [])
        joint.assert_not_called()

    def test_joint_fix_keeps_accepted_helper_but_cannot_use_an_invalid_partial_set(self):
        state = dependency_fixture("dep")
        accept_pair(state, "HELPER")
        app, helper = row("app"), row("helper")
        for single in (app, helper):
            self.assertFalse(planning.combined_requirements_hold(state, "dep", [single]))
        self.assertTrue(planning.combined_requirements_hold(state, "dep", [app, helper]))
        self.assertEqual(planning.select_upgrades(state, 0, 2), [app, helper])
        self.assertEqual(planning.select_upgrades(state, 0, 1), [])
        for reason in ("yanked", "future release", "window", "freeze"):
            with self.subTest(reason=reason):
                blocked = copy.deepcopy(state)
                helper_release = blocked["releases"][f"plain/helper@{FIX}"]
                if reason == "yanked":
                    helper_release["yanked"] = True
                elif reason == "future release":
                    helper_release["day"] = 1
                elif reason == "window":
                    blocked["config"]["deployments"][0]["windows"] = [1]
                else:
                    blocked["freezes"]["dep"] = [{"from": 0, "until": 0}]
                self.assertEqual(planning.select_upgrades(blocked, 0, 2), [])

    def test_joint_helper_uses_the_installed_version_on_each_deployment(self):
        state = fixture([deployment(did) for did in ("z", "a")])
        target(state, "app", OLD, req("helper", None, LATER), eco="wren")
        target(state, "app", FIX, req("helper", LATER), eco="wren")
        for ver in (OLD, FIX, LATER):
            target(state, "helper", ver, eco="wren")
        risk(state, "app", "APP", eco="wren")
        risk(state, "helper", "HELPER", fixed=LATER, eco="wren")
        for did in ("z", "a"):
            installed(state, "helper", "app", did=did, eco="wren",
                      upgrades=("helper",) if did == "a" else ())
            accept_pair(state, "HELPER", did=did)
        expected = [row(pkg, ver, did=did, eco="wren") for did in ("a", "z")
                    for pkg, ver in (("app", FIX), ("helper", LATER))]
        self.assertEqual(planning.select_upgrades(state, 0, 1), [])
        self.assertEqual(planning.select_upgrades(state, 0, 2), expected)

    def test_fresh_ordered_results_for_reordered_inputs_without_mutation(self):
        state = dependency_fixture("z", "a")
        target(state, "helper", LATER)  # Both helper targets are legal; the earlier row wins.
        for did in ("z", "a"):
            accept_pair(state, "HELPER", did=did)
            accept_pair(state, "HELPER", until=1, did=did)
        reordered = copy.deepcopy(state)
        for name in ("advisories", "releases", "scans", "exposures", "acceptances"):
            reordered[name] = dict(reversed(reordered[name].items()))
        reordered["config"]["deployments"].reverse()
        for item in reordered["scans"].values():
            item["packages"].reverse()
        for intervals in reordered["acceptances"].values():
            intervals.reverse()
        expected = [row(pkg, did=did) for did in ("a", "z") for pkg in ("app", "helper")]
        for ordering in (state, reordered):
            before = json.dumps(ordering)
            for _ in range(2):
                self.assertEqual(planning.select_upgrades(ordering, 0, 4), expected)
                self.assertEqual(json.dumps(ordering), before)


def plan_request(day, key):
    return "/plans", {"day": day, "slots": 1}, "ops", key


class AcceptedPlanHTTPTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req
    post = moments.DurableMomentTests.post
    export = moments.DurableMomentTests.export

    def seed(self):
        cfg = config()
        cfg["deployments"][0]["windows"] = list(range(7))
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))
        for package in (VULNERABLE, FIXED):
            self.post(release(0, package), 201)
        self.post(("/advisories", {"day": 0, "advisory_id": "ADV", "package": "pkg",
                                  "ranges": [band(None, FIX)], "severity": 90,
                                  "likelihood": 0}, "feed", "advisory"), 201)
        self.post(scan(0, VULNERABLE), 200)

    def get(self, path):
        status, payload = self.req("GET", path, token="ops")
        self.assertEqual(status, 200, payload)
        return payload

    def expect_plan(self, request, upgrades):
        bookkeeping = {"day", "plans", "history", "moments", "idempotency"}

        def domain():
            return {k: v for k, v in self.export().items() if k not in bookkeeping}

        before = domain()
        response = self.post(request, 201)
        self.assertEqual(json.loads(response[1]), {"plan": {**request[1], "upgrades": upgrades}})
        self.assertEqual(domain(), before)
        return response

    def assert_replays(self, *records):
        before = self.req("GET", "/_test/export", raw_response=True)
        with patch("exposure_service.http.select_upgrades", side_effect=AssertionError("replanned")):
            for request, response in records:
                self.assertEqual(self.post(request, response[0]), response)
        self.assertEqual(self.req("GET", "/_test/export", raw_response=True), before)

    def test_day_zero_acceptance_expires_on_requested_plan_day_without_scan(self):
        self.seed()
        self.post(acceptance(0, 0), 201)
        deployment_before = self.get(DEP_PATH)
        exposures = self.get("/exposures")["exposures"]
        self.assertEqual(len(exposures), 1)
        self.assertEqual(exposures[0]["accepted_until"], 0)
        day_zero = plan_request(0, "covered")
        recorded = self.expect_plan(day_zero, [])
        self.assertEqual(self.export()["day"], 0)
        self.expect_plan(plan_request(1, "expired"), [row("pkg")])
        self.assertEqual(self.get(DEP_PATH), deployment_before)
        self.assertEqual(self.get("/exposures")["exposures"], [{**exposures[0], "accepted_until": None}])
        self.assert_replays((day_zero, recorded))

    def test_failed_upgrade_is_replanned_until_a_real_fixed_version_scan(self):
        self.seed()
        baseline = self.get(DEP_PATH)
        self.assertEqual(baseline["deployment"]["packages"], [VULNERABLE])
        self.assertEqual(baseline["deployment"]["last_scan_day"], 0)
        open_exposures = self.get("/exposures")
        exposure, = open_exposures["exposures"]
        self.assertEqual((exposure["opened_day"], exposure["fix_by"]), (0, 7))
        first, later = plan_request(1, "first"), plan_request(2, "later")
        original = self.expect_plan(first, [row("pkg")])
        duplicate = self.post(plan_request(1, "duplicate"), 409)
        self.assertEqual(json.loads(duplicate[1])["error"]["code"], "already_planned")
        self.assertEqual(self.get(DEP_PATH), baseline)
        self.assertEqual(self.get("/exposures"), open_exposures)
        reproposal = self.expect_plan(later, [row("pkg")])
        self.assertEqual(self.get(DEP_PATH), baseline)
        self.assertEqual(self.get("/exposures"), open_exposures)

        self.post(scan(3, FIXED), 200)
        after_scan = self.get(DEP_PATH)["deployment"]
        self.assertEqual((after_scan["packages"], after_scan["last_scan_day"]), ([FIXED], 3))
        self.assertEqual(self.get("/exposures?as_of=2"), open_exposures)
        self.assertEqual(self.get("/exposures"), {"exposures": [], "has_more": False})
        self.expect_plan(plan_request(4, "fixed"), [])
        self.assert_replays((first, original), (later, reproposal))


if __name__ == "__main__":
    unittest.main()
