import hashlib
import http.client
import json

from tests.test_foundation import HTTPTests


class EcosystemFlowTests(HTTPTests):
    def request(self, method, path, body=None, token=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        if method == "POST" and not path.startswith("/_test/"):
            # Hash the complete request identity to keep the deterministic key
            # bounded even when scan request bodies contain many packages.
            identity = json.dumps([method, path, body], sort_keys=True, separators=(",", ":")).encode()
            headers = {"Idempotency-Key": "s2b-" + hashlib.sha256(identity).hexdigest()}
        else:
            headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        status = response.status
        connection.close()
        return status, json.loads(payload) if payload else None

    def test_ecosystem_release_matching_isolation_and_filtered_exposure(self):
        ecos = ("plain", "wren", "heron", "crane")
        spellings = {"plain": "1.2.0", "wren": "1.2.0+build", "heron": "1.2", "crane": "1.2-1"}
        for eco in ecos:
            payload = {"package": "shared", "version": spellings[eco], "day": 1}
            if eco != "plain": payload["ecosystem"] = eco
            status, result = self.request("POST", "/releases", payload, "feed")
            self.assertEqual(status, 201)
            self.assertEqual(result["release"]["ecosystem"], eco)
        for eco, alternative in (("wren", "1.2.0+other"), ("heron", "1.2.0")):
            payload = {"package": "shared", "version": alternative, "day": 1, "ecosystem": eco}
            status, result = self.request("POST", "/releases", payload, "feed")
            self.assertEqual(status, 409)
            self.assertEqual(result["error"]["code"], "already_released")

        for index, eco in enumerate(ecos):
            aid = "adv" + str(index)
            advisory = {"advisory_id": aid, "package": "shared",
                        "ranges": [{"introduced": None, "fixed": None}],
                        "severity": 80, "likelihood": 1, "day": 1}
            if eco != "plain": advisory["ecosystem"] = eco
            self.assertEqual(self.request("POST", "/advisories", advisory, "feed")[0], 201)
        versions = {"plain": "1.2.0", "wren": "1.2.0+build", "heron": "1.2.0", "crane": "1.2-1"}
        packages = [{"package": "shared", "version": versions[e], "ecosystem": e} for e in reversed(ecos)]
        status, result = self.request("POST", "/deployments/dep/scans",
                                      {"day": 2, "packages": packages}, "scanner")
        self.assertEqual(status, 200)
        emitted = result["deployment"]["packages"]
        self.assertEqual([p["ecosystem"] for p in emitted], sorted(ecos))
        self.assertEqual({p["version"] for p in emitted}, set(versions.values()))
        all_rows = self.request("GET", "/exposures?limit=2", token="team-a")[1]
        self.assertTrue(all_rows["has_more"])
        plain_rows = self.request("GET", "/exposures?ecosystem=plain", token="team-a")[1]
        self.assertEqual([x["ecosystem"] for x in plain_rows["exposures"]], ["plain"])
        self.assertEqual(plain_rows["exposures"][0]["version"], versions["plain"])
        bad = self.request("GET", "/exposures?ecosystem=nope", token="team-a")
        self.assertEqual(bad[0], 422)
        cursor = self.request("GET", "/exposures?ecosystem=wren&limit=1&after=dep/adv1", token="team-a")
        self.assertEqual(cursor[0], 200)

    def test_omitted_ecosystem_is_explicit_plain_and_scan_isolated(self):
        status, result = self.request("POST", "/releases",
                                      {"package": "only", "version": "1.0.0", "day": 1}, "feed")
        self.assertEqual(status, 201)
        self.assertEqual(result["release"]["ecosystem"], "plain")
        status, result = self.request("POST", "/deployments/dep/scans",
                                      {"day": 2, "packages": [{"package": "only", "version": "1.0.0", "ecosystem": "wren"}]}, "scanner")
        self.assertEqual(status, 409)
        self.assertEqual(result["error"]["code"], "unknown_release")
