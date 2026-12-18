import hashlib
import http.client
import json
import re
import unittest

from tests.test_foundation import HTTPTests


class DashboardTests(HTTPTests):
    def request(self, method, path, body=None, token=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        headers = {}
        if method == "POST" and not path.startswith("/_test/"):
            identity = json.dumps([method, path, body], sort_keys=True, separators=(",", ":")).encode()
            headers["Idempotency-Key"] = "dashboard-" + hashlib.sha256(identity).hexdigest()
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse(); payload = response.read(); status = response.status
        connection.close()
        return status, json.loads(payload) if payload else None

    def dashboard(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        connection.request("GET", "/dashboard")
        response = connection.getresponse(); body = response.read().decode(); connection.close()
        self.assertEqual(response.status, 200)
        return body

    def test_dashboard_route_is_public_and_html(self):
        html = self.dashboard()
        for testid in ("dashboard-token", "dashboard-open", "dashboard-refresh", "dashboard-error", "exposures-ecosystem", "exposures"):
            self.assertIn('data-testid="' + testid + '"', html)
        self.assertNotRegex(html, r"(?:src|href)=[\"'](?:https?:)?//")
        self.assertEqual(re.findall(r'<option value="([^"]*)">', html), ["", "plain", "wren", "heron", "crane"])
        self.assertIn("/summary", html); self.assertIn("/exposures?limit=50", html)

    def _populate_four_ecosystems(self):
        versions = {"plain": "1.0.0", "wren": "1.0.0+build", "heron": "1.0", "crane": "1.0-1"}
        for index, ecosystem in enumerate(("plain", "wren", "heron", "crane")):
            release = {"package": "pkg", "version": versions[ecosystem], "day": 1}
            advisory = {"advisory_id": "adv" + str(index), "package": "pkg", "ranges": [{"introduced": None, "fixed": None}], "severity": 80, "likelihood": 1, "day": 1}
            if ecosystem != "plain": release["ecosystem"] = ecosystem; advisory["ecosystem"] = ecosystem
            self.assertEqual(self.request("POST", "/releases", release, "feed")[0], 201)
            self.assertEqual(self.request("POST", "/advisories", advisory, "feed")[0], 201)
        packages = [{"package": "pkg", "version": versions[e], "ecosystem": e} for e in ("crane", "plain", "heron", "wren")]
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day": 2, "packages": packages}, "scanner")[0], 200)

    def test_contract_summary_rows_values_formatting_and_order(self):
        self._populate_four_ecosystems(); html = self.dashboard()
        for name in ("day", "open-exposures", "overdue", "exploited-open", "risk"):
            self.assertIn("summary-'+x[0]", html)
        self.assertEqual(self.request("GET", "/summary", token="ops")[1], {"day": 2, "open_exposures": 4, "overdue": 0, "exploited_open": 0, "risk": 1600})
        rows = self.request("GET", "/exposures?limit=50", token="ops")[1]["exposures"]
        self.assertEqual([r["advisory_id"] for r in rows], ["adv0", "adv1", "adv2", "adv3"])
        self.assertEqual([(r["ecosystem"], r["version"], r["fix_by"]) for r in rows], [("plain", "1.0.0", 32), ("wren", "1.0.0+build", 32), ("heron", "1.0", 32), ("crane", "1.0-1", 32)])
        self.assertIn("row.dataset.testid=id", html)
        self.assertIn("child.dataset.testid=id", html)
        self.assertIn("list.slice(0,50)", html)

    def test_contract_token_visibility_stale_clear_refresh_and_filter(self):
        self._populate_four_ecosystems(); html = self.dashboard()
        self.assertEqual(self.request("GET", "/summary", token="ops")[0], 200); self.assertEqual(self.request("GET", "/summary", token="wrong")[0], 401)
        self.assertIn("Authorization:'Bearer '+token.value", html); self.assertIn("if(!s.ok||!e.ok)throw", html)
        self.assertGreaterEqual(html.count("clearFleet()"), 3); self.assertIn("summary.replaceChildren();exposures.replaceChildren()", html)
        self.assertIn("refresh.addEventListener('click',load)", html); self.assertIn("filter.addEventListener('change'", html); self.assertIn("if(loaded)load()", html); self.assertIn("filter.value?'&ecosystem='", html)
        for ecosystem in ("plain", "wren", "heron", "crane"):
            result = self.request("GET", "/exposures?ecosystem=" + ecosystem, token="ops")[1]
            self.assertEqual({r["ecosystem"] for r in result["exposures"]}, {ecosystem})
        self.assertIn("No exposures match this filter.", html)


if __name__ == "__main__": unittest.main()
