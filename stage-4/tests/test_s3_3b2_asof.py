"""S3-3B2: as_of acceptance + validation on the read routes.

Historical response semantics are defined by S3-3B3/B4: exposures and
summary reconstruct the requested end-of-day view.
"""
import hashlib
import http.client
import json
import unittest
from urllib.parse import quote

from tests.test_foundation import HTTPTests


class AsOfQueryTests(HTTPTests):
    def request(self, method, path, body=None, token=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        headers = {}
        if method == "POST" and not path.startswith("/_test/"):
            identity = json.dumps([method, path, body], sort_keys=True, separators=(",", ":")).encode()
            headers["Idempotency-Key"] = "asof-" + hashlib.sha256(identity).hexdigest()
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse(); payload = response.read(); status = response.status
        connection.close()
        return status, json.loads(payload) if payload else None

    def advance_to(self, day):
        self.assertEqual(self.request("POST", "/releases",
                                      {"package": "pkg", "version": "1.0.0", "day": day},
                                      "feed")[0], 201)
        self.assertEqual(self.store.state["day"], day)

    def rejected(self, path):
        status, body = self.request("GET", path, token="ops")
        self.assertEqual(status, 422, path)
        self.assertEqual(body["error"]["code"], "validation_failed", path)

    def test_exposures_accepts_as_of_within_day(self):
        baseline = self.request("GET", "/exposures", token="ops")[1]
        self.assertEqual(set(baseline), {"exposures", "has_more"})
        self.assertEqual(self.request("GET", "/exposures?as_of=0", token="ops"), (200, baseline))
        self.advance_to(2)
        for value in range(3):
            status, body = self.request("GET", "/exposures?as_of=%d" % value, token="ops")
            self.assertEqual(status, 200, value)
            self.assertEqual(set(body), {"exposures", "has_more"})

    def test_summary_accepts_as_of_within_day(self):
        baseline = self.request("GET", "/summary", token="ops")[1]
        self.assertEqual(set(baseline), {"day", "open_exposures", "overdue", "exploited_open", "risk"})
        self.assertEqual(self.request("GET", "/summary?as_of=0", token="ops"), (200, baseline))
        self.advance_to(2)
        for value in range(3):
            status, body = self.request("GET", "/summary?as_of=%d" % value, token="ops")
            self.assertEqual(status, 200, value)
            self.assertEqual(body["day"], value)

    def test_invalid_as_of_values_rejected_on_both_routes(self):
        self.advance_to(2)
        for value in ["abc", "1.5", "-1", "", quote(" 1"), "0x1"]:
            with self.subTest(value=value):
                self.rejected("/exposures?as_of=" + value)
                self.rejected("/summary?as_of=" + value)
        self.assertEqual(self.store.state["day"], 2)
        self.rejected("/exposures?as_of=3")
        self.rejected("/summary?as_of=3")

    def test_repeated_as_of_rejected(self):
        status, body = self.request("GET", "/exposures?as_of=0&as_of=1", token="ops")
        self.assertEqual(status, 422)
        self.assertEqual(body["error"]["code"], "validation_failed")
        self.assertEqual(body["error"]["message"], "Unknown or repeated query parameter")
        status, body = self.request("GET", "/summary?as_of=0&as_of=1", token="ops")
        self.assertEqual(status, 422)
        self.assertEqual(body["error"]["code"], "validation_failed")

    def test_limit_and_after_checked_before_as_of(self):
        status, body = self.request("GET", "/exposures?limit=abc&as_of=zz", token="ops")
        self.assertEqual(status, 422)
        self.assertEqual(body["error"], {"code": "validation_failed", "message": "Invalid limit"})
        status, body = self.request("GET", "/exposures?after=bad&as_of=zz", token="ops")
        self.assertEqual(status, 422)
        self.assertEqual(body["error"], {"code": "validation_failed", "message": "Invalid cursor"})

    def test_leading_zeros_accepted_like_limit(self):
        self.advance_to(7)
        for value in ["007", "0007"]:
            status, body = self.request("GET", "/exposures?as_of=" + value, token="ops")
            self.assertEqual(status, 200, value)
            status, body = self.request("GET", "/summary?as_of=" + value, token="ops")
            self.assertEqual(status, 200, value)
            self.assertEqual(body["day"], 7)
        self.rejected("/exposures?as_of=0008")
        self.rejected("/summary?as_of=0008")


if __name__ == "__main__":
    unittest.main()
