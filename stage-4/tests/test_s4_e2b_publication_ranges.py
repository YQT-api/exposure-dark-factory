"""HTTP publication range limits and historical retries."""
import json
import unittest
from unittest.mock import patch

from exposure_service.auth import Caller
from exposure_service.mutations import commit_mutation
from exposure_service.store import Store
from tests import test_s1b_mutations as mutations


class PublicationRangeTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req

    @staticmethod
    def body(count, aid="ADV", day=3, **fields):
        return {"advisory_id": aid, "package": "pkg", "severity": 90,
                "likelihood": 100, "day": day,
                "ranges": [{"introduced": None, "fixed": f"{i+1}.0.0"}
                           for i in range(count)], **fields}

    def publish(self, body, key, token="feed"):
        return self.req("POST", "/advisories", body, token, key, True)

    def error(self, result, status, code):
        self.assertEqual(result[0], status, result)
        self.assertEqual(json.loads(result[1])["error"]["code"], code)

    def assert_no_write(self, requests):
        before = self.store.export()
        disk = self.store.path.read_bytes()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            requests()
            replace.assert_not_called()
        self.assertEqual(self.store.export(), before)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def test_range_count_and_corrected_key(self):
        for bad, good in ((0, 1), (11, 10)):
            with self.subTest(count=bad):
                aid = f"ADV-{good}"
                key = f"publication-{good}"
                day = good + 3
                self.assert_no_write(lambda: self.error(
                    self.publish(self.body(bad, aid, day), key), 422, "validation_failed"))
                status, data = self.publish(self.body(good, aid, day), key)
                self.assertEqual(status, 201, data)
                self.assertEqual(len(json.loads(data)["advisory"]["ranges"]), good)
                self.assertEqual(self.store.state["day"], day)

    def test_malformed_range_precedes_replay_and_stale_time(self):
        self.assertEqual(self.publish(self.body(1), "used")[0], 201)
        malformed = self.body(1, day=1)
        malformed["ranges"][0]["introduced"] = "2.0.0"

        def requests():
            self.error(self.publish(malformed, "used"), 422, "validation_failed")
            self.error(self.publish(malformed, "fresh"), 422, "validation_failed")
            for count in (0, 11):
                for key in ("used", "fresh"):
                    self.error(self.publish(self.body(count, day=1), key),
                               422, "validation_failed")

        self.assert_no_write(requests)
        self.assertEqual(self.publish(self.body(1, "CORRECTED", day=4), "fresh")[0], 201)

    def import_pre_bound_publication(self):
        body = self.body(11)

        # Build a real durable publication and its historical snapshot through
        # the mutation boundary, as before HTTP imposed the upper bound.
        def publish(candidate):
            advisory = {name: value for name, value in body.items() if name != "day"}
            advisory.update(ecosystem="plain", published_day=body["day"],
                            exploited_day=None, amended_day=None, withdrawn_day=None)
            candidate["advisories"][body["advisory_id"]] = advisory
            return 201, {"advisory": advisory}

        with self.store.lock:
            original = commit_mutation(self.store, self.store.state, Caller("feed"),
                                       "legacy", "/advisories", body, body["day"], publish)
        self.assertEqual(original[0], 201)
        image = self.req("GET", "/_test/export")[1]
        self.assertEqual(self.req("POST", "/_test/reset", image["config"])[0], 204)
        self.assertEqual(self.req("POST", "/_test/import", image)[0], 204)
        self.store = self.server.store = Store(self.store.path)
        return body, original

    def test_imported_oversized_retry_and_legacy_plain_equivalence(self):
        body, original = self.import_pre_bound_publication()
        self.assertEqual(len(json.loads(original[1])["advisory"]["ranges"]), 11)
        self.assertEqual(self.req("GET", "/advisories/ADV", token="ops")[1]["advisory"]["ranges"],
                         body["ranges"])
        self.assertEqual(self.req("POST", "/tokens", {"role": "feed", "token": "new-feed",
                                                        "day": 8}, "ops", "rotate")[0], 200)

        def requests():
            self.assertEqual(self.publish(body, "legacy", "new-feed"), original)
            self.assertEqual(self.publish({**body, "ecosystem": "plain"}, "legacy", "new-feed"),
                             original)
            self.error(self.publish(body, "legacy"), 401, "unauthenticated")
            self.error(self.publish(body, "legacy", "ops"), 403, "forbidden")

        self.assert_no_write(requests)

    def test_oversized_nonmatches_and_global_precedence(self):
        body, _ = self.import_pre_bound_publication()
        self.assertEqual(self.req("POST", "/releases", {"package": "pkg", "day": 8,
                                                          "version": "1.0.0"},
                                  "feed", "other-path")[0], 201)

        def post(path, payload, key):
            return self.req("POST", path, payload, "feed", key, True)

        def requests():
            for payload, key in ((body, "fresh"), (body, "other-path"),
                                 ({**body, "severity": 91}, "legacy"),
                                 ({**body, "severity": -1}, "legacy")):
                self.error(self.publish(payload, key), 422, "validation_failed")
            self.error(post("/advisories/missing/amendments", body, "legacy"), 404, "not_found")
            self.error(post("/advisories/ADV/amendments", body, "legacy"), 422, "validation_failed")
            self.error(post("/advisories/ADV/amendments", {"day": 1, "severity": 1}, "legacy"),
                       409, "idempotency_key_reuse")
            self.error(self.publish(self.body(1, day=1), "legacy"), 409, "idempotency_key_reuse")

        self.assert_no_write(requests)
        self.error(self.publish(self.body(1, "CORRECTED", day=1), "fresh"), 409, "stale_time")
        self.assertEqual(self.store.state["day"], 8)
        self.assertNotIn("CORRECTED", self.store.state["advisories"])
        self.assertEqual(self.publish(self.body(1, "CORRECTED", day=9), "corrected")[0], 201)
