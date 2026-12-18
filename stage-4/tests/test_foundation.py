import copy
import http.client
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from exposure_service.auth import Caller, authenticate
from exposure_service.http import ROUTES, Server
from exposure_service.store import Store
from exposure_service.validation import (APIError, identifier, integer, object_fields,
                                         package, parse_json, reset_config, version,
                                         version_range, windows)


def config():
    return {"teams": [{"team_id": "alpha", "token": "team-a"},
                      {"team_id": "beta", "token": "team-b"}],
            "deployments": [{"deployment_id": "dep", "team_id": "alpha",
                             "criticality": 5, "windows": [0, 6]}],
            "feed_token": "feed", "scanner_token": "scanner", "ops_token": "ops"}


class ValidationTests(unittest.TestCase):
    def rejects(self, function, values):
        for value in values:
            with self.subTest(function=function.__name__, value=value):
                with self.assertRaises(APIError) as caught:
                    function(value)
                self.assertEqual((caught.exception.status, caught.exception.code),
                                 (422, "validation_failed"))

    def test_versions_and_ranges(self):
        self.assertEqual(version("0.999999999.10"), (0, 999999999, 10))
        self.assertGreater(version("10.0.0"), version("2.0.0"))
        self.rejects(version, [None, True, 1, "01.0.0", "1.2", "1.2.3\n",
                               "1.2.3+meta", "1000000000.0.0", "-1.0.0", "١.0.0"])
        for low, high in [(None, None), (None, "0.0.0"), ("1.0.0", None), ("1.0.0", "2.0.0")]:
            version_range({"introduced": low, "fixed": high})
        self.rejects(version_range, [{}, [], {"introduced": "1.0.0", "fixed": "1.0.0"},
                                    {"introduced": "2.0.0", "fixed": "1.0.0"},
                                    {"introduced": None, "fixed": None, "extra": 0},
                                    {"introduced": False, "fixed": None}])

    def test_names_types_and_boundaries(self):
        for value in ["a", "0" + "-" * 63]:
            self.assertEqual(package(value), value)
        self.rejects(package, ["", "A", "-a", "a" * 65, "a\n", None, 4])
        self.assertEqual(identifier("A_.:-09"), "A_.:-09")
        identifier("a" * 64)
        self.rejects(identifier, ["", "a" * 65, "a/b", "a\n", None, True])
        self.assertEqual(integer(0), 0)
        self.rejects(integer, [True, False, 1.0, -1, None, "1"])
        self.assertEqual(windows([0, 1, 2, 3, 4, 5, 6]), list(range(7)))
        self.rejects(windows, [[], [0, 0], [7], [-1], [True], [1.0], None, "0"])
        self.rejects(lambda v: object_fields(v, ("a",)), [None, [], {}, {"a": 0, "b": 1}])

    def test_json_strictness(self):
        self.assertEqual(parse_json(b'{"a":1}'), {"a": 1})
        self.rejects(parse_json, [b'{"a":1,"a":2}', b'{"nested":{"a":1,"a":2}}',
                                  b'{} {}', b'garbage', b'{', b'\xff', b'{"a":NaN}',
                                  b'{"a":Infinity}'])

    def test_complete_reset_validation(self):
        reset_config(config())
        value = config()
        value["teams"] = []
        value["deployments"] = []
        reset_config(value)
        bad = []
        for field, replacement in [("teams", None), ("deployments", {}), ("feed_token", ""),
                                   ("ops_token", "feed"), ("scanner_token", None)]:
            item = config()
            item[field] = replacement
            bad.append(item)
        for field, replacement in [("criticality", 0), ("criticality", 6), ("criticality", True),
                                   ("criticality", 1.0), ("windows", [False]), ("team_id", "missing"),
                                   ("deployment_id", "alpha"), ("extra", 0)]:
            item = config()
            item["deployments"][0][field] = replacement
            bad.append(item)
        for collection in ["teams", "deployments"]:
            item = config()
            item[collection].append(copy.deepcopy(item[collection][0]))
            bad.append(item)
        item = config()
        item["teams"][0]["token"] = "ops"
        bad.append(item)
        for field in config():
            item = config()
            del item[field]
            bad.append(item)
        self.rejects(reset_config, bad + [[], None, {**config(), "extra": 1}])


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.directory.name) / "state.json")
        self.server = Server(("127.0.0.1", 0), self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port
        self.assertEqual(self.request("POST", "/_test/reset", config())[0], 204)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def request(self, method, path, body=None, token=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        status = response.status
        connection.close()
        return status, json.loads(payload) if payload else None

    def test_health_reset_and_invalid_reset_preserves_everything(self):
        self.assertEqual(self.request("GET", "/health")[0], 200)
        before = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        for raw in [b'{"teams":[]}', b'[]', b'null', b'{} trailing', b'{"x":1,"x":2}']:
            self.assertEqual(self.request("POST", "/_test/reset", raw=raw)[0], 422)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(before["day"], 0)
        for name in ["releases", "advisories", "scans", "plans", "idempotency", "exposures", "changes"]:
            self.assertEqual(before[name], {})
        self.store.state["day"] = 99
        self.store.state["releases"]["old"] = 1
        changed = config()
        changed["feed_token"] = "new-feed"
        self.assertEqual(self.request("POST", "/_test/reset", changed), (204, None))
        self.assertEqual(self.store.state["day"], 0)
        self.assertEqual(self.store.state["releases"], {})
        self.assertEqual(self.request("GET", "/unknown", token="feed")[0], 401)
        self.assertEqual(self.request("GET", "/unknown", token="new-feed")[0], 404)

    def test_route_auth_matrix_and_precedence(self):
        tokens = {"feed": "feed", "scanner": "scanner", "ops": "ops", "team": "team-a"}
        for method, pattern, roles, collection in ROUTES:
            path = pattern.replace("([^/]+)", "dep" if collection == "deployments" else "absent")
            for role, token in tokens.items():
                with self.subTest(method=method, path=path, role=role):
                    expected = 403 if role not in roles else (404 if collection == "advisories" else (200 if method == "GET" else 422))
                    self.assertEqual(self.request(method, path, raw=b'invalid', token=token)[0], expected)
            for token in [None, "unknown"]:
                self.assertEqual(self.request(method, path, raw=b'invalid', token=token)[0], 401)
        self.assertEqual(self.request("POST", "/deployments/absent/scans", raw=b'invalid', token="ops")[0], 403)
        self.assertEqual(self.request("POST", "/deployments/absent/scans", raw=b'invalid', token="scanner")[0], 404)
        self.assertEqual(self.request("GET", "/deployments/dep", token="team-b")[0], 404)
        self.assertEqual(self.request("GET", "/deployments/absent", token="team-a")[0], 404)

    def test_unknown_routes_and_methods(self):
        for method, path in [("GET", "/unknown"), ("PUT", "/releases"), ("WIDGET", "/plans")]:
            for token in [None, "unknown"]:
                self.assertEqual(self.request(method, path, token=token)[0], 401)
            self.assertEqual(self.request(method, path, token="feed")[0], 404)
        for method, path in [("POST", "/health"), ("GET", "/_test/unknown"), ("GET", "/_test/reset")]:
            self.assertEqual(self.request(method, path)[0], 404)

    def test_exposure_query_decision(self):
        for query in ["unknown=x", "limit=1&limit=2", "after=a/b&after=c/d", "limit=0", "limit=501",
                      "limit=true", "after=bad", "after=a/", "deployment_id=dep&deployment_id=dep"]:
            self.assertEqual(self.request("GET", "/exposures?" + query, token="ops")[0], 422)
        for query in ["limit=1", "limit=500", "after=dep/advisory", "deployment_id=dep"]:
            self.assertEqual(self.request("GET", "/exposures?" + query, token="ops")[0], 200)
        self.assertEqual(self.request("GET", "/exposures?deployment_id=dep", token="team-b")[0], 404)

    def test_stable_identity(self):
        caller = authenticate("Bearer team-a", self.store.state)
        self.assertEqual(caller, Caller("team", "alpha"))
        self.store.state["config"]["teams"][0]["token"] = "rotated"
        self.assertEqual(authenticate("Bearer rotated", self.store.state).identity, caller.identity)
        with self.assertRaises(APIError):
            authenticate("Bearer team-a", self.store.state)

    def test_atomic_write_order_and_failure_preserves_state(self):
        import exposure_service.store as module
        events = []
        original_fsync = module.os.fsync
        original_replace = module.os.replace

        def fsync(fd):
            events.append("fsync")
            original_fsync(fd)

        def replace(source, destination):
            events.append("replace")
            original_replace(source, destination)

        with patch.object(module.os, "fsync", side_effect=fsync), patch.object(module.os, "replace", side_effect=replace):
            self.assertEqual(self.request("POST", "/_test/reset", config())[0], 204)
        self.assertEqual(events, ["fsync", "replace", "fsync"])
        before = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        candidate = config()
        candidate["deployments"][0]["criticality"] = 3
        with patch.object(module.os, "replace", side_effect=OSError("injected write failure")):
            self.assertEqual(self.request("POST", "/_test/reset", candidate)[0], 500)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(list(self.store.path.parent.iterdir()), [self.store.path])

        original_fsync = module.os.fsync
        def fail_directory_fsync(fd):
            if stat.S_ISDIR(module.os.fstat(fd).st_mode):
                raise OSError("injected directory sync failure")
            original_fsync(fd)
        candidate["deployments"][0]["criticality"] = 2
        with patch.object(module.os, "fsync", side_effect=fail_directory_fsync):
            status, payload = self.request("POST", "/_test/reset", candidate)
        self.assertEqual(status, 500)
        self.assertEqual(payload["error"]["code"], "storage_error")
        reopened = Store(self.store.path)
        self.assertEqual(self.store.state, reopened.state)
        self.assertEqual(self.store.state["config"], candidate)
        self.assertEqual(self.store.state["config"]["deployments"][0]["criticality"], 2)


class RestartTests(unittest.TestCase):
    def test_module_entrypoint_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            path = Path(directory) / "durable.json"
            environment = {**os.environ, "PORT": str(port), "STATE_PATH": str(path)}

            def request(method, route, body=None, token=None):
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                connection.request(method, route, body=None if body is None else json.dumps(body),
                                   headers={} if token is None else {"Authorization": "Bearer " + token})
                response = connection.getresponse()
                result = response.status, response.read()
                connection.close()
                return result

            def start():
                process = subprocess.Popen([sys.executable, "-m", "exposure_service"], env=environment,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.addCleanup(lambda: stop(process))
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        self.fail(str(process.communicate()))
                    try:
                        self.assertEqual(request("GET", "/health")[0], 200)
                        return process
                    except OSError:
                        time.sleep(0.02)
                self.fail("Server failed to become ready")

            def stop(process):
                if process.poll() is None:
                    process.kill()
                process.communicate(timeout=3)

            process = start()
            self.assertEqual(request("POST", "/_test/reset", config())[0], 204)
            stop(process)
            self.assertEqual(json.loads(path.read_text())["config"], config())
            restarted = start()
            for token in ["feed", "scanner", "ops", "team-a", "team-b"]:
                self.assertEqual(request("GET", "/unknown", token=token)[0], 404)
            self.assertEqual(request("GET", "/unknown", token="bad")[0], 401)
            self.assertEqual(request("GET", "/deployments/dep", token="team-a")[0], 200)
            self.assertEqual(request("GET", "/deployments/dep", token="team-b")[0], 404)
            stop(restarted)


if __name__ == "__main__":
    unittest.main()
