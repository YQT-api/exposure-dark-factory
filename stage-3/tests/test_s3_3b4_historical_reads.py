from tests.test_foundation import config
from tests.test_s3_3b2_asof import AsOfQueryTests


class HistoricalSummaryAndFilteringTests(AsOfQueryTests):
    def _populate(self):
        self.assertEqual(self.request("POST", "/releases", {"package": "pkg", "version": "2.0.0", "day": 0}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/advisories", {"advisory_id": "ADV", "package": "pkg", "severity": 90, "likelihood": 999, "day": 1, "ranges": [{"introduced": None, "fixed": "10.0.0"}]}, "feed")[0],  201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 1, "packages": [{"package": "pkg", "version": "2.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/advisories/ADV/exploited", {"day": 2}, "feed")[0], 200)
        self.advance_to(8)

    def test_summary_counts_and_risk_use_historical_day_and_weights(self):
        self._populate()
        self.assertEqual(self.request("GET", "/summary?as_of=1", token="ops")[1], {"day": 1, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 450})
        self.assertEqual(self.request("GET", "/summary?as_of=2", token="ops")[1], {"day": 2, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 4500})
        # Advance with a distinct release key; the shared helper's pkg/1.0.0
        # already exists from advancing to day 8.
        self.assertEqual(self.request("POST", "/releases", {"package": "clock", "version": "1.0.0", "day": 9}, "feed")[0], 201)
        self.assertEqual(self.store.state["day"], 9)
        self.assertEqual(self.request("GET", "/summary?as_of=9", token="ops")[1], {"day": 9, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 22500})

    def test_filters_pagination_and_cursor_match_historical_unqualified_view(self):
        cfg = config()
        cfg["deployments"].append({"deployment_id": "other-dep", "team_id": "beta",
                                   "criticality": 1, "windows": [0]})
        self.assertEqual(self.request("POST", "/_test/reset", cfg)[0], 204)
        self._populate()
        self.assertEqual(self.request("POST", "/releases", {"package": "other", "version": "1.0.0", "day": 8}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/advisories", {"advisory_id": "BETA", "package": "other", "severity": 40, "likelihood": 1, "day": 8, "ranges": [{"introduced": None, "fixed": None}]}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 8, "packages": [{"package": "pkg", "version": "2.0.0"}, {"package": "other", "version": "1.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/deployments/other-dep/scans", {
            "day": 8, "packages": [{"package": "pkg", "version": "2.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 9, "packages": []}, "scanner")[0], 200)

        def get(query):
            return self.request("GET", "/exposures?as_of=8" + ("&" + query if query else ""), token="ops")
        status, full = get("")
        self.assertEqual(status, 200)
        rows = full["exposures"]
        self.assertEqual([(r["deployment_id"], r["advisory_id"]) for r in rows],
                         [("dep", "ADV"), ("dep", "BETA"), ("other-dep", "ADV")])
        self.assertFalse(full["has_more"])
        self.assertEqual(get("limit=1")[1], {"exposures": rows[:1], "has_more": True})
        self.assertEqual(get("limit=1&after=dep%2FADV")[1], {"exposures": rows[1:2], "has_more": True})
        self.assertEqual(get("after=dep%2FBETA")[1], {"exposures": rows[2:], "has_more": False})
        self.assertEqual(get("ecosystem=plain")[1], full)
        self.assertEqual(get("ecosystem=wren")[1], {"exposures": [], "has_more": False})
        self.assertEqual(get("deployment_id=dep")[1], {"exposures": rows[:2], "has_more": False})
        self.assertEqual(get("deployment_id=other-dep")[1], {"exposures": rows[2:], "has_more": False})
