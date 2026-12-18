"""Pinned criterion 14–15 historical exposure coverage."""
import copy
import threading
from exposure_service.store import Store
from exposure_service.http import Server
from tests.test_s3_3b2_asof import AsOfQueryTests


class AsOfCoverageTests(AsOfQueryTests):
    def setup_exposure(self):
        self.advance_to(1)
        self.assertEqual(self.request("POST", "/advisories", {"advisory_id":"A", "package":"pkg", "severity":90, "likelihood":999, "day":3, "ranges":[{"introduced":None,"fixed":"2.0.0"}]}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day":4,"packages":[{"package":"pkg","version":"1.0.0"}]}, "scanner")[0], 200)

    def restart_service(self):
        """Replace the HTTP service while retaining its on-disk state."""
        path = self.store.path
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.store = Store(path)
        self.server = Server(("127.0.0.1", 0), self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def test_multiday_snapshot_then_version_and_via_roundtrip(self):
        self.setup_exposure()
        status, past = self.request("GET", "/exposures?as_of=4", token="ops")
        self.assertEqual(status, 200)
        e = past["exposures"][0]
        self.assertEqual((e["version"], e["via"]), ("1.0.0", ["pkg"]))
        other = Store(self.store.path.parent / "roundtrip.json")
        other.import_state(copy.deepcopy(self.store.export())); self.store = other
        self.assertEqual(self.request("GET", "/exposures?as_of=4", token="ops"), (200, past))

    def test_restart_reconstructs_historical_as_of_response(self):
        self.setup_exposure()
        before = self.request("GET", "/exposures?as_of=4", token="ops")
        self.assertEqual(before[0], 200)
        self.restart_service()
        self.assertEqual(self.request("GET", "/exposures?as_of=4", token="ops"), before)

    def test_historical_version_and_via_change_after_state_changes(self):
        # Keep the exposure open while changing both the installed version and
        # dependency graph, so each as-of response proves its then-current
        # version/via rather than merely showing one sample value.
        self.assertEqual(self.request("POST", "/releases", {"package":"pkg", "version":"1.0.0", "day":1}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/releases", {"package":"app", "version":"1.0.0", "day":1, "requires":[{"package":"pkg", "range":{"introduced":None,"fixed":None}}]}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/advisories", {"advisory_id":"A", "package":"pkg", "severity":90, "likelihood":999, "day":3, "ranges":[{"introduced":None,"fixed":"3.0.0"}]}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day":4,"packages":[{"package":"app","version":"1.0.0"},{"package":"pkg","version":"1.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/releases", {"package":"pkg", "version":"2.0.0", "day":5}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/releases", {"package":"app", "version":"2.0.0", "day":5}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {"day":6,"packages":[{"package":"app","version":"2.0.0"},{"package":"pkg","version":"2.0.0"}]}, "scanner")[0], 200)
        old = self.request("GET", "/exposures?as_of=4", token="ops")[1]["exposures"][0]
        new = self.request("GET", "/exposures?as_of=6", token="ops")[1]["exposures"][0]
        self.assertEqual((old["version"], old["via"]), ("1.0.0", ["app"]))
        self.assertEqual((new["version"], new["via"]), ("2.0.0", ["pkg"]))
        self.assertNotEqual((old["version"], old["via"]), (new["version"], new["via"]))

    def test_exploited_timing_and_overdue_strict_boundary(self):
        self.setup_exposure()
        before = self.request("GET", "/exposures?as_of=4", token="ops")[1]["exposures"][0]
        self.assertEqual(before["fix_by"], 11)
        self.assertFalse(before["exploited"]); self.assertFalse(before["overdue"])
        self.assertEqual(self.request("POST", "/advisories/A/exploited", {"day":6}, "feed")[0], 200)
        self.assertEqual(self.request("POST", "/tokens", {"role":"feed", "token":"feed2", "day":20}, "ops")[0], 200)
        values = {d:self.request("GET", f"/exposures?as_of={d}", token="ops")[1]["exposures"][0] for d in (5,6,11,12)}
        self.assertFalse(values[5]["exploited"]); self.assertTrue(values[6]["exploited"])
        self.assertFalse(values[11]["overdue"]); self.assertTrue(values[12]["overdue"])

    def test_history_includes_same_day_open_and_excludes_same_day_close(self):
        route = "/deployments/dep/scans"
        packages = [{"package": "pkg", "version": "1.0.0"}]
        self.setup_exposure()
        for day, scanned in ((6, []), (7, packages), (7, []), (8, packages)):
            self.assertEqual(self.request("POST", route, {"day": day, "packages": scanned}, "scanner")[0], 200)
        for day, opened in ((3, None), (4, 4), (5, 4), (6, None), (7, None), (8, 8)):
            with self.subTest(day=day):
                status, data = self.request("GET", f"/exposures?as_of={day}", token="ops")
                self.assertEqual(status, 200)
                self.assertFalse(data["has_more"])
                self.assertEqual([e["opened_day"] for e in data["exposures"]],
                                 [] if opened is None else [opened])
