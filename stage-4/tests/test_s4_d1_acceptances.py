"""4D1: durable accepted-risk intervals and their HTTP read lifecycle."""
import copy
import json
import unittest
from unittest.mock import patch

from tests import test_s1b_mutations as mutations
from tests import test_s4_c2a_moments as moments
from tests.test_foundation import config
from tests.test_s4_c2b2_late_scans import VULNERABLE, release, scan
from tests.test_s4_c3_known_reads import totals


PATH = "/acceptances"
PAIR = "dep/ADV"


def acceptance(day, until, *, did="dep", aid="ADV", token="team-a", key="k"):
    return PATH, {"deployment_id": did, "advisory_id": aid, "until": until, "day": day}, token, key


def replay_key(role, key, team_id=None):
    return json.dumps([[role, team_id], key], separators=(",", ":"))


class AcceptanceTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req
    post = moments.DurableMomentTests.post
    export = moments.DurableMomentTests.export
    reopen = moments.DurableMomentTests.reopen
    transfer = moments.DurableMomentTests.transfer
    stage3_client = moments.DurableMomentTests.stage3_client

    def add_beta_deployment(self):
        cfg = config()
        cfg["deployments"].append({**cfg["deployments"][0], "deployment_id": "other",
                                   "team_id": "beta", "criticality": 2})
        self.assertEqual(self.req("POST", "/_test/reset", cfg), (204, None))

    def publish(self, aid="ADV", day=1):
        return "/advisories", {"advisory_id": aid, "package": "pkg", "day": day,
                               "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                               "severity": 90, "likelihood": 0}, "feed", f"publish-{aid}"

    def seed(self, *, other=False):
        self.post(release(1), 201)
        self.post(self.publish(), 201)
        self.post(scan(2, VULNERABLE, key="opening-scan"), 200)
        if other:
            self.post(scan(2, VULNERABLE, deployment="other"), 200)

    def advance(self, day):
        self.post(release(day, {**VULNERABLE, "package": f"clock-{day}"}), 201)

    def get(self, path, token="ops"):
        status, body = self.req("GET", path, token=token)
        self.assertEqual(status, 200, (path, body))
        return body

    def images(self):
        return (self.req("GET", "/_test/export", raw_response=True), self.store.path.read_bytes())

    def error(self, response, status, code):
        payload = json.loads(response[1]) if isinstance(response[1], bytes) else response[1]
        self.assertEqual((response[0], payload["error"]["code"]), (status, code))

    def assert_only_refusal(self, request, status, code, stored_key):
        before = self.export()
        response = self.post(request, status)
        self.error(response, status, code)
        after = self.export()
        self.assertEqual(after["idempotency"].pop(stored_key), {
            "request": {"path": request[0], "body": request[1]},
            "response": {"status": status, "body": response[1].decode()},
        })
        self.assertEqual(after, before)
        (_, exported), disk = self.images()
        self.assertEqual(exported, disk)
        return response

    def capture_reads(self, *queries):
        before = self.images()
        with (patch.object(self.store, "replace") as replace,
              patch("exposure_service.http.commit_mutation") as commit,
              patch("exposure_service.http.select_upgrades") as plan):
            results = tuple(self.req("GET", route + query, token="ops", raw_response=True)
                            for query in queries for route in ("/exposures", "/summary"))
        replace.assert_not_called()
        commit.assert_not_called()
        plan.assert_not_called()
        self.assertEqual(self.images(), before)
        return results

    def test_exact_body_and_key_validation_do_not_write(self):
        self.seed()
        body = acceptance(2, 2)[1]
        bad_bodies = {f"missing {field}": {k: v for k, v in body.items() if k != field}
                      for field in body}
        bad_bodies.update({"extra from": {**body, "from": 2}, "extra field": {**body, "owner": "alpha"},
                           "nonobject": [], "inverted": {**body, "until": 1}})
        for field in ("deployment_id", "advisory_id"):
            for value in ("", "bad/id", "A" * 65, 42):
                bad_bodies[f"{field}={value!r}"] = {**body, field: value}
        for field in ("day", "until"):
            for value in (-1, "2", 2.0, True, None):
                bad_bodies[f"{field}={value!r}"] = {**body, field: value}
        before = self.images()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            for name, invalid in bad_bodies.items():
                with self.subTest(body=name):
                    self.error(self.req("POST", PATH, invalid, "team-a", "save-key"),
                               422, "validation_failed")
            for key in (None, "", "x" * 201):
                with self.subTest(key=key):
                    self.error(self.req("POST", PATH, body, "team-a", key), 422, "validation_failed")
        replace.assert_not_called()
        self.assertEqual(self.images(), before)
        # Both endpoints of the key-length range are valid; failed validation
        # using save-key did not claim it.
        for key in ("a", "x" * 200, "save-key"):
            self.post(acceptance(2, 2, key=key), 201)

    def test_pair_is_saved_atomically_with_moment_and_replay(self):
        self.seed()
        self.post(("/plans", {"day": 2, "slots": 0}, "ops", "existing-plan"), 201)
        for day, until, token, key, identity in (
                (2, 2, "team-a", "at-opening", ("team", "alpha")),
                (4, 40, "ops", "later", ("ops", None))):
            before = self.export()
            disk = self.store.path.read_bytes()
            request = acceptance(day, until, token=token, key=key)
            if token == "team-a":
                with patch("exposure_service.store.os.replace", side_effect=OSError("test write failure")):
                    self.error(self.post(request, 500), 500, "storage_error")
                self.assertEqual(self.export(), before)
                self.assertEqual(self.store.path.read_bytes(), disk)
            with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
                _, raw = self.post(request, 201)
            replace.assert_called_once()
            interval = {"deployment_id": "dep", "advisory_id": "ADV", "from": day, "until": until}
            self.assertEqual(json.loads(raw), {"acceptance": interval})
            expected = copy.deepcopy(before)
            expected["day"] = day
            expected.setdefault("acceptances", {}).setdefault(PAIR, []).append(interval)
            stored_key = replay_key(identity[0], key, identity[1])
            expected["idempotency"][stored_key] = {
                "request": {"path": PATH, "body": request[1]},
                "response": {"status": 201, "body": raw.decode()},
            }
            expected["moments"].append({"day": day, "position": len(before["moments"]),
                                        "replay_key": stored_key})
            after = self.export()
            image = after["history"][-1]
            self.assertEqual(image["day"], day)
            metadata = {"format", "history", "history_floor", "baseline", "moments", "scan_floor", "known_floor"}
            self.assertEqual(image["state"], {"format": 1, **{k: v for k, v in expected.items() if k not in metadata}})
            self.assertEqual(set(image["state"]["exposures"][PAIR]),
                             {"deployment_id", "advisory_id", "opened_day", "fix_by"})
            expected["history"].append(image)
            self.assertEqual(after, expected)
            self.assertEqual(json.loads(self.store.path.read_bytes()), after)

    def test_freeze_order_refusals_scoping_and_rotation(self):
        self.add_beta_deployment()
        self.seed(other=True)
        original = acceptance(2, 10, key="shared")
        created = self.post(original, 201)
        self.post(acceptance(2, 9, did="other", token="team-b", key="shared"), 201)
        self.post(acceptance(2, 8, did="other", token="ops", key="shared"), 201)
        missing = acceptance(30, 35, aid="UNKNOWN", key="missing-advisory")
        refused = self.assert_only_refusal(missing, 409, "not_exposed",
                                          replay_key("team", "missing-advisory", "alpha"))
        self.post(scan(3, key="close"), 200)
        self.assert_only_refusal(acceptance(3, 4, key="closed-pair"), 409, "not_exposed",
                                 replay_key("team", "closed-pair", "alpha"))
        for did in ("missing", "other"):
            self.assert_only_refusal(acceptance(3, 4, did=did, aid="UNKNOWN", key=did),
                                     404, "not_found", replay_key("team", did, "alpha"))
        self.assert_only_refusal(acceptance(2, 10, did="missing", key="stale"),
                                 409, "stale_time", replay_key("team", "stale", "alpha"))

        self.post(("/tokens", {"day": 4, "team_id": "alpha", "token": "rotated"}, "ops", "rotate"), 200)
        bad = {**original[1], "deployment_id": "missing", "until": True}
        before = self.images()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            for token, status, code in (("wrong", 401, "unauthenticated"),
                                        ("feed", 403, "forbidden"), ("scanner", 403, "forbidden")):
                self.error(self.req("POST", PATH, bad, token, None), status, code)
            self.error(self.post(original, 401), 401, "unauthenticated")
            for key in ("fresh", "shared"):
                self.error(self.req("POST", PATH, bad, "rotated", key), 422, "validation_failed")
            self.error(self.post(acceptance(2, 11, did="missing", token="rotated", key="shared"), 409),
                       409, "idempotency_key_reuse")
            self.error(self.post(("/freezes", {"deployment_id": "dep", "day": 2, "from": 2, "until": 10},
                                  "rotated", "shared"), 409), 409, "idempotency_key_reuse")
            retry = acceptance(2, 10, token="rotated", key="shared")
            self.assertEqual(self.post(retry, 201), created)  # now stale and closed
        replace.assert_not_called()
        self.assertEqual(self.images(), before)

        self.post(self.publish("UNKNOWN", day=5), 201)
        self.post(scan(5, VULNERABLE), 200)
        self.advance(31)
        self.assertEqual([row["advisory_id"] for row in self.get("/exposures?deployment_id=dep")["exposures"]],
                         ["ADV", "UNKNOWN"])
        before = self.images()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            self.assertEqual(self.post(acceptance(30, 35, aid="UNKNOWN", token="rotated",
                                                  key="missing-advisory"), 409), refused)
        replace.assert_not_called()
        self.assertEqual(self.images(), before)
        self.post(acceptance(31, 35, aid="UNKNOWN", token="rotated"), 201)

    def test_inclusive_overlaps_exact_summary_and_dashboard_states(self):
        self.add_beta_deployment()
        self.post(release(1), 201)
        self.post(release(1, {**VULNERABLE, "package": "root",
                              "requires": [{"package": "pkg", "range": {"introduced": None, "fixed": None}}]}), 201)
        self.post(self.publish(), 201)
        self.post(self.publish("Z"), 201)
        self.post(("/advisories/ADV/exploited", {"day": 1}, "feed", "flag"), 200)
        self.post(scan(2, VULNERABLE, {**VULNERABLE, "package": "root"}), 200)
        # Keep the same advisories open on another deployment to check pair scope.
        self.post(scan(2, VULNERABLE, deployment="other"), 200)
        self.post(acceptance(12, 18), 201)
        self.post(acceptance(12, 15, aid="Z", token="ops"), 201)
        self.post(acceptance(13, 14, token="ops"), 201)
        self.assertEqual(self.get("/summary"), totals(13, 4, 9900, overdue=2, exploited=2))
        dashboard_rows = self.get("/exposures?limit=50")["exposures"]
        html = self.req("GET", "/dashboard", raw_response=True)
        self.assertEqual(html[0], 200)
        self.assertIn(b"['state',x.exploited?'exploited':(x.overdue?'overdue':'open')]", html[1])
        self.assertIn(b"'exposure-'+x.deployment_id+'/'+x.advisory_id", html[1])
        states = {f"{r['deployment_id']}/{r['advisory_id']}":
                  "exploited" if r["exploited"] else "overdue" if r["overdue"] else "open"
                  for r in dashboard_rows}
        self.assertEqual(states, {"dep/ADV": "exploited", "dep/Z": "open",
                                  "other/ADV": "exploited", "other/Z": "overdue"})
        self.assertEqual([r["accepted_until"] for r in dashboard_rows], [18, 15, None, None])
        self.advance(19)

        for query, day, ends, risk, overdue in (
                ("?as_of=11&known=19", 11, (None, None), 34650, 4),
                ("?as_of=12&known=12", 12, (18, 15), 9900, 2),
                ("?as_of=14&known=19", 14, (18, 15), 9900, 2),
                ("?as_of=15&known=18", 15, (18, 15), 9900, 2),
                ("?as_of=16&known=18", 16, (18, None), 12150, 3),
                ("?as_of=18", 18, (18, None), 12150, 3),
                ("?as_of=19&known=19", 19, (None, None), 34650, 4),
                ("", 19, (None, None), 34650, 4)):
            with self.subTest(query=query):
                rows = self.get("/exposures" + query)
                expected = [{**VULNERABLE, "deployment_id": did, "advisory_id": aid,
                             "opened_day": 2, "fix_by": 9, "exploited": aid == "ADV",
                             "via": ["root"] if did == "dep" else ["pkg"],
                             "accepted_until": end, "overdue": end is None}
                            for (did, aid), end in zip(
                                (("dep", "ADV"), ("dep", "Z"), ("other", "ADV"), ("other", "Z")),
                                (*ends, None, None))]
                self.assertEqual(rows, {"exposures": expected, "has_more": False})
                self.assertEqual(self.get("/summary" + query), totals(day, 4, risk, overdue=overdue, exploited=2))

        page = "?as_of=14&known=19&ecosystem=plain&limit=1"
        first = self.get("/exposures" + page + "&deployment_id=dep", "team-a")
        self.assertTrue(first["has_more"])
        self.assertEqual([r["accepted_until"] for r in first["exposures"]], [18])
        second = self.get("/exposures" + page + "&after=dep/ADV", "team-a")
        self.assertFalse(second["has_more"])
        self.assertEqual([(r["advisory_id"], r["accepted_until"]) for r in second["exposures"]], [("Z", 15)])
        third = self.get("/exposures" + page + "&after=dep/Z", "team-b")
        self.assertTrue(third["has_more"])
        self.assertEqual([(r["deployment_id"], r["accepted_until"]) for r in third["exposures"]], [("other", None)])
        self.error(self.req("GET", "/exposures" + page + "&deployment_id=other", token="team-a"), 404, "not_found")
        self.error(self.req("GET", "/exposures" + page, token="feed"), 403, "forbidden")
        self.error(self.req("GET", "/summary?as_of=14&known=19", token="team-a"), 403, "forbidden")
        self.assertEqual(self.get("/exposures?ecosystem=wren&as_of=14&known=19"),
                         {"exposures": [], "has_more": False})

    def test_late_scan_admission_image_reopen_restart_and_transfer(self):
        self.seed()
        success = acceptance(4, 10, key="accepted")
        first = self.post(success, 201)
        self.advance(6)
        self.assertEqual(self.get("/exposures?as_of=4")["exposures"][0]["accepted_until"], 10)
        self.post(scan(3, key="late-close"), 200)
        failed = acceptance(6, 11, key="closed")
        refusal = self.assert_only_refusal(failed, 409, "not_exposed", replay_key("team", "closed", "alpha"))
        self.advance(9)
        self.post(scan(7, VULNERABLE, key="late-reopen"), 200)
        document = self.export()
        at_admission = next(image["state"] for image in document["history"] if image["day"] == 4)
        self.assertEqual(at_admission["exposures"], {})
        self.assertEqual(at_admission["acceptances"], document["acceptances"])
        self.assertEqual(document["acceptances"], {PAIR: [json.loads(first[1])["acceptance"]]})
        self.assertEqual(at_admission["idempotency"][replay_key("team", "accepted", "alpha")]["response"],
                         {"status": first[0], "body": first[1].decode()})
        before_accepting = next(image["state"] for image in document["history"] if image["day"] == 3)
        self.assertFalse(before_accepting.get("acceptances"))
        at_reopen = next(image["state"] for image in document["history"] if image["day"] == 7)
        self.assertEqual(at_reopen["acceptances"], document["acceptances"])
        self.assertEqual((document["scan_floor"], document["known_floor"], document["history_floor"]), (0, 0, 0))
        self.assertEqual([m["day"] for m in document["moments"]], [1, 1, 2, 4, 6, 3, 9, 7])

        for query, day, opened, until in (
                ("?as_of=3&known=4", 3, 2, None),
                ("?as_of=4&known=4", 4, 2, 10),
                ("?as_of=4&known=6", 4, None, None),
                ("?as_of=4", 4, None, None),
                ("?as_of=7&known=8", 7, None, None),
                ("?as_of=7&known=9", 7, 7, 10),
                ("", 9, 7, 10)):
            with self.subTest(query=query):
                expected = [] if opened is None else [{**VULNERABLE, "deployment_id": "dep",
                            "advisory_id": "ADV", "opened_day": opened, "fix_by": opened + 7,
                            "accepted_until": until, "overdue": False, "exploited": False, "via": ["pkg"]}]
                self.assertEqual(self.get("/exposures" + query), {"exposures": expected, "has_more": False})
                self.assertEqual(self.get("/summary" + query),
                                 totals(day, len(expected), 450 if opened is not None and until is None else 0))

        queries = ("", "?as_of=4", "?as_of=4&known=4", "?as_of=4&known=6", "?as_of=3&known=4",
                   "?as_of=7&known=8", "?as_of=7&known=9", "?as_of=4&known=99")
        expected = self.capture_reads(*queries)
        for transition in (self.reopen, lambda: self.transfer(document)):
            transition()
            self.assertEqual(self.export(), document)
            self.assertEqual(self.capture_reads(*queries), expected)
            before = self.images()
            with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
                self.assertEqual(self.post(success, 201), first)
                self.assertEqual(self.post(failed, 409), refusal)
            replace.assert_not_called()
            self.assertEqual(self.images(), before)

    def test_pre_acceptance_format_two_file_and_import(self):
        self.seed()
        self.advance(4)
        old = self.export()
        self.assertEqual(old["format"], 2)
        for image in (old, old["baseline"]["state"], *(entry["state"] for entry in old["history"])):
            self.assertNotIn("acceptances", image)
        queries = ("", "?as_of=2", "?as_of=2&known=2")
        reads = self.capture_reads(*queries)
        for status, raw in reads[::2]:
            self.assertEqual(status, 200)
            self.assertIsNone(json.loads(raw)["exposures"][0]["accepted_until"])
        self.reopen()
        self.assertEqual(self.export(), old)
        self.assertEqual(self.capture_reads(*queries), reads)
        self.transfer(old)
        self.assertEqual(self.export(), old)
        self.assertEqual(self.capture_reads(*queries), reads)
        self.post(acceptance(4, 7), 201)
        continued = self.export()
        self.assertEqual(continued["baseline"], old["baseline"])
        self.assertEqual(continued["history"][:-1], old["history"])
        self.assertEqual(self.get("/exposures")["exposures"][0]["accepted_until"], 7)

    def test_acceptance_at_genuine_stage_three_import_floor(self):
        old = self.stage3_client()
        clock = release(6, {**VULNERABLE, "package": "clock"}, key="legacy-clock")
        legacy_requests = [(release(1, key="legacy-release"), 201), (self.publish(), 201),
                           (scan(2, VULNERABLE, key="legacy-scan"), 200), (clock, 201)]
        legacy_responses = [self.post(request, status, old) for request, status in legacy_requests]
        legacy = old("GET", "/_test/export")[1]
        self.assertEqual(self.req("POST", "/_test/import", legacy), (204, None))
        imported = self.export()
        self.assertEqual((imported["scan_floor"], imported["known_floor"], imported["history_floor"]), (6, 6, 0))
        accepted = acceptance(6, 7, key="at-floor")
        created = self.post(accepted, 201)
        self.advance(8)
        grown = self.export()
        self.assertEqual(grown["baseline"], imported["baseline"])
        self.assertEqual(grown["history"][:len(legacy["history"])], legacy["history"])
        self.assertEqual((grown["scan_floor"], grown["known_floor"], grown["history_floor"]), (6, 6, 0))
        expected_ends = {"": None, "?as_of=5&known=6": None, "?as_of=6&known=6": 7, "?as_of=7": 7}
        for query, until in expected_ends.items():
            self.assertEqual(self.get("/exposures" + query)["exposures"][0]["accepted_until"], until)
        bad_query = "?as_of=5&known=5"
        for route in ("/exposures", "/summary"):
            self.error(self.req("GET", route + bad_query, token="ops"), 422, "validation_failed")
        reads = self.capture_reads(*expected_ends, bad_query)
        for transition in (self.reopen, lambda: self.transfer(grown)):
            transition()
            self.assertEqual(self.capture_reads(*expected_ends, bad_query), reads)
            for (request, status), response in zip(legacy_requests, legacy_responses):
                self.assertEqual(self.post(request, status), response)
            self.assertEqual(self.post(accepted, 201), created)
            self.assertEqual(self.export(), grown)

    def test_malformed_intervals_and_native_moments_are_rejected_atomically(self):
        self.seed()
        self.post(acceptance(4, 10, key="saved"), 201)
        self.advance(6)
        valid = self.export()
        before = self.images()

        def acceptance_replays(candidate):
            key = replay_key("team", "saved", "alpha")
            for image in (candidate, *(entry["state"] for entry in candidate["history"])):
                if key in image["idempotency"]:
                    yield image["idempotency"][key]

        def change_request(candidate, **changes):
            for record in acceptance_replays(candidate):
                record["request"]["body"].update(changes)

        def change_response(candidate, **changes):
            for record in acceptance_replays(candidate):
                record["response"].update(changes)

        def backdate_in_acceptance_order(candidate):
            moments = candidate["moments"]
            moments[-2], moments[-1] = moments[-1], moments[-2]
            for pos, moment in enumerate(moments):
                moment["position"] = pos

        def change_caller(candidate, role, team_id):
            old_key = replay_key("team", "saved", "alpha")
            new_key = replay_key(role, "saved", team_id)
            for moment in candidate["moments"]:
                if moment["replay_key"] == old_key:
                    moment["replay_key"] = new_key
            for image in (candidate, *(entry["state"] for entry in candidate["history"])):
                records = image["idempotency"]
                if old_key in records:
                    records[new_key] = records.pop(old_key)

        def interval(candidate, **changes):
            candidate["acceptances"][PAIR][0].update(changes)

        cases = {
            "wrong collection type": lambda d: d.update(acceptances=[]),
            "wrong pair key": lambda d: d["acceptances"].update({"missing/ADV": d["acceptances"].pop(PAIR)}),
            "missing advisory": lambda d: d["acceptances"].update({"dep/UNKNOWN": [
                {**d["acceptances"].pop(PAIR)[0], "advisory_id": "UNKNOWN"}]}),
            "non-integer start": lambda d: interval(d, **{"from": True}),
            "non-integer end": lambda d: interval(d, until=10.0),
            "inverted": lambda d: interval(d, until=3),
            "future start": lambda d: interval(d, **{"from": 7}),
            "orphan interval": lambda d: interval(d, until=11),
            "missing snapshot interval": lambda d: d["history"][-1]["state"].pop("acceptances"),
            "wrong caller role": lambda d: change_caller(d, "feed", None),
            "wrong team owner": lambda d: change_caller(d, "team", "beta"),
            "bad request day": lambda d: change_request(d, day=5),
            "bad request until": lambda d: change_request(d, until=True),
            "unexpected request field": lambda d: change_request(d, **{"from": 4}),
            "backdated acceptance moment": backdate_in_acceptance_order,
            "wrong replay status": lambda d: change_response(d, status=200),
            "wrong replay body": lambda d: change_response(d, body='{"acceptance":{}}'),
        }
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            for name, modify in cases.items():
                with self.subTest(case=name):
                    candidate = copy.deepcopy(valid)
                    modify(candidate)
                    self.error(self.req("POST", "/_test/import", candidate), 422, "validation_failed")
                    self.assertEqual(self.images(), before)
        replace.assert_not_called()


if __name__ == "__main__":
    unittest.main()
