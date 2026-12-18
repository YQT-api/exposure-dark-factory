"""C2B: observable Stage-3 export/import history round-trip."""
import copy
import unittest
import threading

from exposure_service.http import Server
from exposure_service.store import Store
from tests.test_s3_3b3_coverage import AsOfCoverageTests


class Stage3RoundTripTests(AsOfCoverageTests):
    def test_second_import_preserves_state_requires_history_and_floor(self):
        self.setup_exposure()
        # Model a genuine Stage-2 import: it has a populated day-4 document
        # but no Stage-3 history metadata, so day 4 becomes the explicit floor.
        stage2_document = copy.deepcopy(self.store.export())
        stage2_document.pop("history")
        stage2_document.pop("history_floor")
        self.assertEqual(self.request("POST", "/_test/import", stage2_document)[0], 204)
        self.assertEqual(self.store.state["history_floor"], 4)
        self.assertEqual(self.store.state["history"][0]["day"], 4)
        self.assertEqual(self.request("POST", "/releases", {
            "package": "app", "version": "2.0.0", "day": 5,
            "requires": [{"package": "pkg", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]}, "feed")[0], 201)
        self.assertEqual(self.request("POST", "/deployments/dep/scans", {
            "day": 6, "packages": [{"package": "app", "version": "2.0.0"},
                                    {"package": "pkg", "version": "1.0.0"}]}, "scanner")[0], 200)
        self.assertEqual(self.request("POST", "/advisories/A/exploited", {"day": 7}, "feed")[0], 200)

        original_document = copy.deepcopy(self.store.export())
        original_view = {
            path: self.request("GET", path, token="ops")
            for path in ("/exposures?as_of=4", "/exposures?as_of=6", "/exposures?as_of=7", "/summary?as_of=6")
        }
        self.assertEqual(original_document["releases"]["app@2.0.0"]["requires"], [{
            "package": "pkg", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}])

        self.server.shutdown(); self.server.server_close(); self.thread.join()
        first = Store(self.store.path.parent / "first-import.json")
        first.import_state(original_document)
        self.store = first
        self.server = Server(("127.0.0.1", 0), self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start(); self.port = self.server.server_port
        first_export = copy.deepcopy(self.store.export())
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        second = Store(self.store.path.parent / "second-import.json")
        second.import_state(first_export)
        self.store = second
        self.server = Server(("127.0.0.1", 0), self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start(); self.port = self.server.server_port

        after_document = self.store.export()
        for collection in ("config", "day", "releases", "advisories", "scans", "plans", "idempotency", "exposures", "changes", "freezes", "token_history"):
            self.assertEqual(after_document[collection], original_document[collection], collection)
        self.assertEqual(after_document["history_floor"], original_document["history_floor"])
        self.assertEqual(after_document["history"], original_document["history"])
        self.assertEqual(after_document["releases"]["app@2.0.0"]["requires"], original_document["releases"]["app@2.0.0"]["requires"])
        for path, expected in original_view.items():
            self.assertEqual(self.request("GET", path, token="ops"), expected, path)
        for route in ("/exposures", "/summary", "/deployments/dep"):
            status, body = self.request("GET", route + "?as_of=3", token="ops")
            self.assertEqual(status, 422, route)
            self.assertEqual(body["error"]["code"], "validation_failed")
        for route in ("/exposures", "/summary", "/deployments/dep"):
            self.assertEqual(self.request("GET", route + "?as_of=4", token="ops")[0], 200)


if __name__ == "__main__":
    unittest.main()
