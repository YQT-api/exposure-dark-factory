import unittest

from exposure_service.planning import combined_requirements_hold, select_upgrades


class CombinedRequirementTests(unittest.TestCase):
    def setUp(self):
        self.state = {"scans": {"d": {"packages": [
            {"package": "app", "version": "1.0.0"},
            {"package": "lib", "version": "1.0.0"},
            {"package": "other", "version": "1.0.0"},
        ]}}, "releases": {}}

    def release(self, package, ver, requires=(), eco="plain"):
        key = eco + "/" + package + ver
        self.state["releases"][key] = {"package": package, "version": ver,
            "ecosystem": eco, "requires": list(requires)}

    @staticmethod
    def req(package, low=None, high=None):
        return {"package": package, "range": {"introduced": low, "fixed": high}}

    def test_outgoing_requirement_and_missing_package(self):
        self.release("app", "2.0.0", [self.req("lib", "2.0.0")])
        upgrade = {"package": "app", "version": "2.0.0"}
        self.assertFalse(combined_requirements_hold(self.state, "d", [upgrade]))
        self.assertTrue(combined_requirements_hold(self.state, "d", [upgrade, {"package": "lib", "version": "2.0.0"}]))
        self.release("absent", "2.0.0", [self.req("missing")])
        self.state["scans"]["d"]["packages"].append({"package": "absent", "version": "1.0.0"})
        self.assertFalse(combined_requirements_hold(self.state, "d", [{"package": "absent", "version": "2.0.0"}]))

    def test_incoming_and_unrelated_old_violation(self):
        self.release("other", "1.0.0", [self.req("lib", "2.0.0")])
        self.assertTrue(combined_requirements_hold(self.state, "d", [{"package": "app", "version": "1.1.0"}]))
        self.assertFalse(combined_requirements_hold(self.state, "d", [{"package": "lib", "version": "1.0.0"}]))

    def test_equivalent_version_and_simultaneous_endpoints(self):
        self.state["scans"]["d"]["packages"][0]["ecosystem"] = "wren"
        self.state["scans"]["d"]["packages"][1]["ecosystem"] = "wren"
        self.release("app", "2.0.0+build", [self.req("lib", "1.0.0", "3.0.0")], "wren")
        self.release("lib", "2.0.0", eco="wren")
        self.assertTrue(combined_requirements_hold(self.state, "d", [
            {"package": "app", "version": "2.0.0", "ecosystem": "wren"},
            {"package": "lib", "version": "2.0.0", "ecosystem": "wren"}]))

    def test_running_release_equivalence_and_requirement_range_boundaries(self):
        app, lib, _ = self.state["scans"]["d"]["packages"]
        app.update(version="1.0.0+scan", ecosystem="wren")
        lib.update(version="1.0.0-alpha", ecosystem="wren")
        self.release("app", "1.0.0+catalog", [self.req("lib", "1.0.0+min", "2.0.0+max")], "wren")
        for ver, holds in (("1.0.0-rc.2", False), ("1.0.0+installed", True),
                           ("2.0.0-rc.1", True), ("2.0.0+installed", False)):
            with self.subTest(version=ver):
                self.assertIs(combined_requirements_hold(self.state, "d", [
                    {"package": "lib", "version": ver, "ecosystem": "wren"}]), holds)
        # The catalog has no release for the new running version of app, so
        # the incoming requirement cannot be inherited from its old release.
        app["version"] = "1.1.0"
        self.assertTrue(combined_requirements_hold(self.state, "d", [
            {"package": "lib", "version": "2.0.0+installed", "ecosystem": "wren"}]))

    def test_other_ecosystems_cannot_satisfy_outgoing_requirement(self):
        self.release("app", "2.0.0", [self.req("lib")], "wren")
        app = self.state["scans"]["d"]["packages"][0]
        app["ecosystem"] = "wren"
        upgrade = {"package": "app", "version": "2.0.0", "ecosystem": "wren"}
        self.assertFalse(combined_requirements_hold(self.state, "d", [upgrade]))


if __name__ == "__main__":
    unittest.main()

class SelectorRegressionTests(unittest.TestCase):
    def test_simultaneous_three_upgrade_fix_and_two_slot_limit(self):
        from tests.test_s1d_planning import fixture, deployment, release, advisory, scan
        state = fixture([deployment()])
        a, b, c = '1.0.0', '1.1.0', '2.0.0'
        def req(package, low=None, high=None):
            return {'package': package, 'range': {'introduced': low, 'fixed': high}}
        for ver in (a, b, c): release(state, 'libz', ver)
        for package in ('api', 'worker'):
            for ver in (a, c):
                release(state, package, ver)
                state['releases'][package + '@' + ver]['requires'] = [
                    req('libz', None, b) if ver == a else req('libz', b, c if package == 'worker' else None)]
        advisory(state, 'A', 'libz', fixed=b)
        scan(state, packages=[{'package': p, 'version': a} for p in ('api', 'worker', 'libz')])
        self.assertEqual(select_upgrades(state, 0, 3), [
            {'deployment_id':'dep','package':'api','version':c,'ecosystem':'plain'},
            {'deployment_id':'dep','package':'libz','version':b,'ecosystem':'plain'},
            {'deployment_id':'dep','package':'worker','version':c,'ecosystem':'plain'}])
        self.assertEqual(select_upgrades(state, 0, 2), [])

    def test_selector_does_not_return_invalid_union(self):
        from tests.test_s1d_planning import fixture, deployment, release, advisory, scan
        state = fixture([deployment()]); a, c = '1.0.0', '2.0.0'
        for package in ('app', 'lib'):
            for ver in (a, c): release(state, package, ver)
            advisory(state, package, package)
        state['releases']['app@2.0.0']['requires'] = [
            {'package':'lib','range':{'introduced':None,'fixed':c}}]
        scan(state, packages=[{'package':p,'version':a} for p in ('app','lib')])
        upgrades = select_upgrades(state, 0, 2)
        self.assertTrue(combined_requirements_hold(state, 'dep', upgrades))
