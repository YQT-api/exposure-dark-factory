import unittest

from tests import test_s1b_mutations as mutation_tests


class ReleaseExposureContracts(unittest.TestCase):
    setUp = mutation_tests.MutationTests.setUp
    tearDown = mutation_tests.MutationTests.tearDown
    req = mutation_tests.MutationTests.req

    def release(self, package, version="1.0.0", day=1, **extra):
        body = {"package": package, "version": version, "day": day, **extra}
        return self.req("POST", "/releases", body, "feed", package + version)

    def scan(self, packages, day=2):
        return self.req("POST", "/deployments/dep/scans",
                        {"day": day, "packages": packages}, "scanner",
                        "scan" + str(day))

    def publish(self, package="leaf", day=1):
        return self.req("POST", "/advisories", {
            "advisory_id": "ADV-" + package, "package": package,
            "ranges": [{"introduced": None, "fixed": "9.0.0"}],
            "severity": 50, "likelihood": 1, "day": day}, "feed",
            "adv" + package)

    def test_release_defaults_and_preserves_requirement_text(self):
        status, payload = self.release("plain")
        self.assertEqual(status, 201)
        self.assertEqual(payload["release"]["requires"], [])
        requirement = {"package": "dep", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}
        status, payload = self.release("app", version="2.0.0", day=2,
                                       requires=[requirement])
        self.assertEqual(status, 201)
        self.assertEqual(payload["release"]["requires"], [requirement])

    def test_ten_wren_requirements_keep_original_text(self):
        requirements = [
            {"package": f"lib-{i}",
             "range": {"introduced": "1.2.0-rc.2+source", "fixed": "1.2.0+build"}}
            for i in range(10)
        ]
        status, body = self.release("app", ecosystem="wren", requires=requirements)
        self.assertEqual(status, 201)
        self.assertEqual(body["release"]["requires"], requirements)
        releases = self.req("GET", "/_test/export")[1]["releases"]
        self.assertEqual(set(releases), {"wren/app@1.0.0"})
        self.assertEqual(releases["wren/app@1.0.0"]["requires"], requirements)

    def test_invalid_requirements_are_atomic(self):
        self.assertEqual(self.release("stable")[0], 201)
        before = self.req("GET", "/_test/export")[1]
        disk = self.store.path.read_bytes()

        def req(name="dep", low=None, high=None):
            return {"package": name, "range": {"introduced": low, "fixed": high}}

        cases = {
            "not a list": "not a requirement list",
            "eleven entries": [req(f"p{i}") for i in range(11)],
            "duplicate": [req(), req()],
            "self": [req("new")],
            "invalid name": [req("bad_name")],
            "missing range": [{"package": "dep"}],
            "non-object range": [{"package": "dep", "range": None}],
            "missing endpoint": [{"package": "dep", "range": {"introduced": None}}],
            "reversed range": [req(low="2.0.0", high="1.0.0")],
            "equivalent bounds": [req(low="2.0.0+a", high="2.0.0+b")],
            "invalid version": [req(high="bad")],
            "wrong ecosystem syntax": [req(low="1.0rc1")],
            "non-object entry": ["not an entry"],
            "nested list entry": [[{"package": "dep"}]],
        }
        for name, requires in cases.items():
            with self.subTest(case=name):
                status, body = self.release("new", day=2, ecosystem="wren", requires=requires)
                self.assertEqual(status, 422)
                self.assertEqual(body["error"]["code"], "validation_failed")
                self.assertEqual(self.req("GET", "/_test/export")[1], before)
                self.assertEqual(self.store.path.read_bytes(), disk)

    def test_requires_validation_precedes_replay_stale_and_release_conflicts(self):
        self.assertEqual(self.release("stable", day=2)[0], 201)
        before = self.req("GET", "/_test/export")[1]
        invalid = {"package": "stable", "version": "1.0.0", "day": 1, "requires": None}
        for token, key, status, code in (
            (None, "stable1.0.0", 401, "unauthenticated"),
            ("ops", "stable1.0.0", 403, "forbidden"),
            ("feed", "stable1.0.0", 422, "validation_failed"),
            ("feed", "fresh", 422, "validation_failed"),
        ):
            with self.subTest(token=token, key=key):
                actual, body = self.req("POST", "/releases", invalid, token, key)
                self.assertEqual((actual, body["error"]["code"]), (status, code))
        actual, body = self.req("POST", "/releases", {**invalid, "day": 2}, "feed", "fresh")
        self.assertEqual((actual, body["error"]["code"]), (422, "validation_failed"))
        self.assertEqual(self.req("GET", "/_test/export")[1], before)

    def test_via_declared_edge_even_when_range_not_satisfied(self):
        self.assertEqual(self.release("app", requires=[{"package": "lib", "range": {"introduced": "2.0.0", "fixed": "3.0.0"}}])[0], 201)
        self.assertEqual(self.release("lib")[0], 201)
        self.publish("lib")
        self.assertEqual(self.scan([{"package": "app", "version": "1.0.0"},
                                    {"package": "lib", "version": "1.0.0"}])[0], 200)
        exposures = self.req("GET", "/exposures", token="ops")[1]["exposures"]
        self.assertEqual(next(e for e in exposures if e["package"] == "lib")["via"], ["app"])

    def test_via_direct_transitive_diamond_cycle_and_missing(self):
        specs = [
            ("leaf", "1.0.0", []),
            ("left", "1.0.0", [{"package": "leaf", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
            ("right", "1.0.0", [{"package": "leaf", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
            ("app", "1.0.0", [{"package": "left", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}, {"package": "right", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
            ("cycle-a", "1.0.0", [{"package": "cycle-b", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
            ("cycle-b", "1.0.0", [{"package": "cycle-a", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
            ("missing", "1.0.0", [{"package": "absent", "range": {"introduced": "1.0.0", "fixed": "2.0.0"}}]),
        ]
        for package, version, requires in specs:
            self.assertEqual(self.release(package, version=version, requires=requires)[0], 201)
        self.publish("leaf")
        self.publish("cycle-a")
        self.publish("missing")
        packages = [{"package": p, "version": "1.0.0"} for p, _, _ in specs]
        self.assertEqual(self.scan(packages)[0], 200)
        exposures = self.req("GET", "/exposures", token="ops")[1]["exposures"]
        by_package = {e["package"]: e["via"] for e in exposures}
        self.assertEqual(by_package["leaf"], ["app"])
        self.assertEqual(by_package["cycle-a"], [])
        self.assertEqual(by_package["missing"], ["missing"])

    def test_via_same_name_in_two_ecosystems_keeps_graphs_separate(self):
        requirement = {"package": "leaf", "range": {"introduced": None, "fixed": None}}
        for root in ("z-root", "a-root"):
            self.assertEqual(self.release(root, ecosystem="wren", requires=[requirement])[0], 201)
        for ecosystem in ("plain", "wren"):
            self.assertEqual(self.release("leaf", version="1.0.0" if ecosystem == "plain"
                                          else "1.0.0+build", ecosystem=ecosystem)[0], 201)
            self.assertEqual(self.req("POST", "/advisories", {
                "advisory_id": "adv-" + ecosystem, "package": "leaf", "ecosystem": ecosystem,
                "ranges": [{"introduced": None, "fixed": None}],
                "severity": 50, "likelihood": 1, "day": 1}, "feed")[0], 201)
        self.assertEqual(self.scan([
            {"package": p, "version": "1.0.0", "ecosystem": eco}
            for p, eco in (("z-root", "wren"), ("leaf", "plain"), ("leaf", "wren"), ("a-root", "wren"))
        ])[0], 200)
        for path in ("/exposures", "/exposures?as_of=2"):
            with self.subTest(path=path):
                status, body = self.req("GET", path, token="ops")
                self.assertEqual(status, 200)
                self.assertEqual([(e["ecosystem"], e["package"], e["via"]) for e in body["exposures"]],
                                 [("plain", "leaf", ["leaf"]), ("wren", "leaf", ["a-root", "z-root"])])


if __name__ == "__main__":
    unittest.main()
