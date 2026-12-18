from urllib.parse import quote

from tests.test_s3_3b2_asof import AsOfQueryTests

from exposure_service.store import state_snapshot


class HistoricalDeploymentTests(AsOfQueryTests):
    def test_historical_deployment_fields_scans_and_not_found(self):
        self.assertEqual(self.request("POST", "/releases", {"package": "pkg", "version": "1.0.0", "day": 1}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 1, "packages": [{"package": "pkg", "version": "1.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/deployments/dep/changes", {"day": 2, "criticality": 2, "windows": [1, 2]}, "ops")[0], 200)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 3, "packages": []}, "scanner")[0], 200)
        current = self.request("GET", "/deployments/dep", token="ops")[1]["deployment"]
        prior = self.request("GET", "/deployments/dep?as_of=1", token="ops")
        self.assertEqual(prior[0], 200)
        self.assertEqual(prior[1]["deployment"]["criticality"], 5)
        self.assertEqual(prior[1]["deployment"]["windows"], [0, 6])
        self.assertEqual(prior[1]["deployment"]["last_scan_day"], 1)
        self.assertEqual(prior[1]["deployment"]["packages"], [{"package": "pkg", "version": "1.0.0", "ecosystem": "plain"}])
        self.assertEqual(self.request("GET", "/deployments/dep?as_of=0", token="ops")[1]["deployment"]["last_scan_day"], None)
        self.assertEqual(self.request("GET", "/deployments/dep?as_of=2", token="ops")[1]["deployment"]["criticality"], 2)
        self.assertEqual(self.request("GET", "/deployments/dep?as_of=2", token="ops")[1]["deployment"]["windows"], [1, 2])
        self.assertEqual(self.request("GET", "/deployments/dep?as_of=2", token="ops")[1]["deployment"]["last_scan_day"], 1)
        self.assertEqual(self.request("GET", "/deployments/dep?as_of=3", token="ops")[1]["deployment"], current)

    def test_deployment_added_after_as_of_is_not_found(self):
        self.advance_to(2)
        # There is no public deployment-create mutation. Import a valid
        # day-3 configuration with its retained day-2 snapshot instead.
        exported = self.store.export()
        document = dict(state_snapshot(exported), history=exported["history"],
                        history_floor=exported["history_floor"])
        document["day"] = 3
        document["config"]["deployments"].append({
            "deployment_id": "later", "team_id": "alpha", "criticality": 4,
            "windows": [0, 6],
        })
        with self.store.lock:
            self.store.import_state(document)
        self.assertEqual(self.request("GET", "/deployments/later", token="ops")[0], 200)
        self.assertEqual(self.request("GET", "/deployments/later?as_of=3", token="ops")[0], 200)
        historical = self.request("GET", "/deployments/later?as_of=2", token="ops")
        ordinary = self.request("GET", "/deployments/absent", token="ops")
        self.assertEqual(ordinary, (404, {"error": {"code": "not_found", "message": "Resource not found"}}))
        self.assertEqual(historical, ordinary)

    def test_as_of_validation_and_current_not_found_shape(self):
        for value in ("-1", "x", "99", "", "1.5", quote(" 0"), "0x0"):
            status, body = self.request("GET", "/deployments/dep?as_of=" + value, token="ops")
            self.assertEqual(status, 422)
            self.assertEqual(body["error"]["code"], "validation_failed")
        status, body = self.request("GET", "/deployments/absent?as_of=0", token="ops")
        expected = (404, {"error": {"code": "not_found", "message": "Resource not found"}})
        self.assertEqual((status, body), expected)

    def test_deployment_query_boundaries_and_repeated_parameters(self):
        self.advance_to(2)
        for value in ("0", "1", "2", "0002"):
            with self.subTest(value=value):
                self.assertEqual(self.request("GET", "/deployments/dep?as_of=" + value, token="ops")[0], 200)
        for query in ("as_of=0&as_of=1", "unknown=0", "as_of=3"):
            with self.subTest(query=query):
                self.rejected("/deployments/dep?" + query)
