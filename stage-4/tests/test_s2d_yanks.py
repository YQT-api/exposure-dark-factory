import hashlib
import http.client
import json
import unittest

from tests.test_foundation import HTTPTests


class YankTests(HTTPTests):
    def request(self, method, path, body=None, token=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        identity = json.dumps([method, path, body], sort_keys=True,
                              separators=(",", ":")).encode()
        headers = {"Idempotency-Key": "y-" + hashlib.sha256(identity).hexdigest()}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        conn.request(method, path, body=data, headers=headers)
        response = conn.getresponse(); payload = response.read(); conn.close()
        return response.status, json.loads(payload) if payload else None

    def test_yank_resolves_spelling_and_ecosystem_identity(self):
        releases = [("plain", "1.2.0", None), ("wren", "1.2.0+build", "1.2.0+other"),
                    ("heron", "1.2", "1.2.0"), ("crane", "1.2-1", "1.2-1")]
        for index, (eco, released, request_version) in enumerate(releases, 1):
            body = {"package": "pkg" + eco, "version": released, "day": index * 2 - 1}
            if eco != "plain": body["ecosystem"] = eco
            self.assertEqual(self.request("POST", "/releases", body, "feed")[0], 201)
            yank = dict(body, version=request_version or released, day=index * 2)
            status, result = self.request("POST", "/yanks", yank, "feed")
            self.assertEqual(status, 200)
            self.assertEqual(result["yank"], {"ecosystem": eco, "package": body["package"],
                                               "version": released, "day": index * 2})
        status, result = self.request("POST", "/yanks",
                                      {"package": "pkgplain", "version": "1.2.0", "day": 10,
                                       "ecosystem": "wren"}, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "unknown_release"))

    def test_yank_mutation_uses_auth_validation_stale_order_and_idempotency(self):
        release = {"package": "yank-semantics", "version": "1.0.0", "day": 5}
        self.assertEqual(self.request("POST", "/releases", release, "feed")[0], 201)

        status, result = self.request("POST", "/yanks", {**release, "day": 4})
        self.assertEqual((status, result["error"]["code"]), (401, "unauthenticated"))
        status, result = self.request("POST", "/yanks", {**release, "day": 4}, "ops")
        self.assertEqual((status, result["error"]["code"]), (403, "forbidden"))
        status, result = self.request("POST", "/yanks", {"package": "bad", "version": "1.0.0"}, "feed")
        self.assertEqual((status, result["error"]["code"]), (422, "validation_failed"))

        # The ordinary mutation order rejects stale time before release lookup/action.
        status, result = self.request("POST", "/yanks", {"package": "missing", "version": "1.0.0", "day": 4}, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "stale_time"))
        status, result = self.request("POST", "/yanks", {**release, "day": 4}, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "stale_time"))

        first = self.request("POST", "/yanks", {**release, "day": 5}, "feed")
        self.assertEqual(first[0], 200)
        self.assertEqual(self.request("POST", "/yanks", {**release, "day": 5}, "feed"), first)

    def test_yanked_upgrade_is_excluded_from_new_plan(self):
        for version in ("1.0.0", "2.0.0"):
            self.assertEqual(self.request("POST", "/releases",
                                          {"package": "planned", "version": version, "day": 0},
                                          "feed")[0], 201)
        advisory = {"advisory_id": "planned-vuln", "package": "planned",
                    "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                    "severity": 90, "likelihood": 0, "day": 0}
        self.assertEqual(self.request("POST", "/advisories", advisory, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans",
                                      {"day": 0, "packages": [{"package": "planned",
                                                                  "version": "1.0.0"}]},
                                      "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/yanks",
                                      {"package": "planned", "version": "2.0.0", "day": 0},
                                      "feed")[0], 200)
        status, result = self.request("POST", "/plans", {"day": 0, "slots": 1}, "ops")
        self.assertEqual(status, 201)
        self.assertEqual(result["plan"]["upgrades"], [])

    def test_yanked_installed_release_remains_scanned_and_exposed(self):
        release = {"package": "installed-yanked", "version": "1.0.0", "day": 0}
        self.assertEqual(self.request("POST", "/releases", release, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/yanks",
                                      {**release, "day": 1}, "feed")[0], 200)
        advisory = {"advisory_id": "installed-yanked-vuln", "package": "installed-yanked",
                    "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                    "severity": 90, "likelihood": 0, "day": 2}
        self.assertEqual(self.request("POST", "/advisories", advisory, "feed")[0], 201)

        status, result = self.request("POST", "/deployments/dep/scans",
                                      {"day": 3, "packages": [{
                                          "package": "installed-yanked", "version": "1.0.0"}]},
                                      "scanner")
        self.assertEqual(status, 200)
        self.assertEqual(result["deployment"]["packages"], [{
            "package": "installed-yanked", "version": "1.0.0", "ecosystem": "plain"}])

        status, result = self.request("GET", "/exposures", token="ops")
        self.assertEqual(status, 200)
        self.assertEqual(result, {"exposures": [{
            "deployment_id": "dep", "advisory_id": "installed-yanked-vuln",
            "package": "installed-yanked", "version": "1.0.0", "ecosystem": "plain",
            "opened_day": 3, "fix_by": 10, "via": ["installed-yanked"], "exploited": False,
            "overdue": False, "accepted_until": None}],
            "has_more": False})

    def test_unknown_repeat_persistence_and_retry(self):
        unknown = {"package": "missing", "version": "1.0.0", "day": 1}
        status, result = self.request("POST", "/yanks", unknown, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "unknown_release"))
        released = {"package": "saved", "version": "1.0.0", "day": 1}
        self.assertEqual(self.request("POST", "/releases", released, "feed")[0], 201)
        yank = dict(released, day=2)
        first = self.request("POST", "/yanks", yank, "feed")
        self.assertEqual(first[0], 200)
        self.assertEqual(self.request("POST", "/yanks", yank, "feed"), first)
        different = dict(yank, day=3)
        status, result = self.request("POST", "/yanks", different, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "already_yanked"))
        exported = self.request("GET", "/_test/export")[1]
        self.assertTrue(exported["releases"]["saved@1.0.0"]["yanked"])
        self.assertEqual(self.request("POST", "/_test/import", exported)[0], 204)
        status, result = self.request("POST", "/yanks", {**yank, "day": 4}, "feed")
        self.assertEqual((status, result["error"]["code"]), (409, "already_yanked"))


if __name__ == "__main__":
    unittest.main()
