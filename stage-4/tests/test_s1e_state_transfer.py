import copy
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from exposure_service.http import Server
from exposure_service.store import Store, initial_state, state_snapshot
from tests.test_foundation import config


class StateTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "state.json")
        self.server = Server(("127.0.0.1", 0), Store(Path(self.tmp.name) / "state.json"))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port
        self.store = self.server.store
        self.call("POST", "/_test/reset", config())

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.tmp.cleanup()

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
        conn.request(method, path, body=data, headers=headers or {})
        response = conn.getresponse(); raw = response.read(); status = response.status
        conn.close()
        return status, (json.loads(raw) if raw else None)

    def test_round_trip_captures_state_and_idempotency_replays(self):
        request = {"package": "pkg", "version": "1.0.0", "day": 2}
        headers = {"Idempotency-Key": "release-key", "Authorization": "Bearer feed"}
        status, first = self.call("POST", "/releases", request, headers)
        self.assertEqual(status, 201)
        exported_status, exported = self.call("GET", "/_test/export")
        self.assertEqual(exported_status, 200)
        for field in ("format", "config", "day", "token_history", "releases",
                      "advisories", "scans", "changes", "exposures", "plans",
                      "idempotency"):
            self.assertIn(field, exported)
        self.assertEqual(exported["day"], 2)
        self.assertTrue(exported["token_history"])
        self.assertEqual(len(exported["idempotency"]), 1)

        before = copy.deepcopy(self.store.state)
        bad = copy.deepcopy(exported); bad["releases"]["pkg@1.0.0"]["version"] = "not-a-version"
        self.assertEqual(self.call("POST", "/_test/import", bad)[0], 422)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.call("POST", "/_test/import", exported)[0], 204)
        replay_status, replay = self.call("POST", "/releases", request, headers)
        self.assertEqual((replay_status, replay), (status, first))
        self.assertEqual(self.store.state["day"], 2)

    def test_stage1_import_migrates_records_but_preserves_replay_record(self):
        """A real Stage 1-shaped export is upgraded without rewriting retries."""
        legacy_request = {"package": "legacy", "version": "1.0.0", "day": 3}
        legacy_response = '{"release":{"package":"legacy","version":"1.0.0","day":3}}'
        legacy = state_snapshot(initial_state(config()))
        legacy["day"] = 3
        legacy["releases"] = {"legacy@1.0.0": dict(legacy_request)}
        legacy["idempotency"] = {
            '[["feed",null],"legacy-key"]': {
                "request": {"path": "/releases", "body": legacy_request},
                "response": {"status": 201, "body": legacy_response},
            }
        }

        self.assertEqual(self.call("POST", "/_test/import", legacy)[0], 204)
        self.assertEqual(self.store.state["releases"]["legacy@1.0.0"]["ecosystem"], "plain")
        self.assertEqual(self.store.state["idempotency"], legacy["idempotency"])
        status, replay = self.call("POST", "/releases", legacy_request,
                                   {"Idempotency-Key": "legacy-key", "Authorization": "Bearer feed"})
        self.assertEqual((status, replay), (201, json.loads(legacy_response)))

    def test_import_rejects_wrong_shape_without_changing_disk(self):
        before = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        for candidate in ({"format": 1}, [], None, {"format": True}):
            self.assertEqual(self.call("POST", "/_test/import", candidate)[0], 422)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), disk)


if __name__ == "__main__":
    unittest.main()
