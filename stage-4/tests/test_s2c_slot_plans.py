import unittest

from tests.test_s1d_planning import deployment, fixture
from exposure_service.exposures import reconcile
from exposure_service.planning import select_upgrades


class SlotSharingTests(unittest.TestCase):
    def make_state(self, ecosystem, versions, installed, deployments):
        state = fixture([deployment(d, windows=[0]) for d in deployments])
        for text in versions:
            key = (ecosystem + "/" if ecosystem != "plain" else "") + "libz@" + text
            row = {"package": "libz", "version": text, "day": 0}
            if ecosystem != "plain": row["ecosystem"] = ecosystem
            state["releases"][key] = row
        advisory = {"advisory_id": "vuln", "package": "libz",
                    "ranges": [{"introduced": None, "fixed": ("2.0.0" if ecosystem == "plain" or ecosystem == "wren" else "2.0")}],
                    "severity": 90, "likelihood": 0, "published_day": 0,
                    "exploited_day": None}
        if ecosystem != "plain": advisory["ecosystem"] = ecosystem
        state["advisories"]["vuln"] = advisory
        for did in deployments:
            item = {"package": "libz", "version": installed}
            if ecosystem != "plain": item["ecosystem"] = ecosystem
            state["scans"][did] = {"packages": [item], "last_scan_day": 0}
            reconcile(state, 0, deployment_id=did)
        return state

    def test_criterion_17_shared_ecosystem_target_and_plain_individual_slots(self):
        for ecosystem, versions, installed in [
            ("heron", ["1.0", "2.0", "2.1"], "1.0"),
            ("crane", ["1.0", "2.0", "2.1"], "2.1"),
            ("wren", ["1.0.0", "2.0.0", "2.1.0"], "1.0.0"),
        ]:
            with self.subTest(ecosystem=ecosystem):
                state = self.make_state(ecosystem, versions, installed, ["a", "b", "c"])
                selected = select_upgrades(state, 0, 1)
                self.assertEqual(len(selected), 3)
                self.assertEqual({u["version"] for u in selected}, {versions[1]})
                self.assertEqual({u["deployment_id"] for u in selected}, {"a", "b", "c"})
                self.assertTrue(all(u["ecosystem"] == ecosystem for u in selected))
        state = self.make_state("plain", ["1.0.0", "2.0.0", "2.1.0"], "1.0.0", ["a", "b", "c"])
        one, two = select_upgrades(state, 0, 1), select_upgrades(state, 0, 2)
        self.assertEqual(len(one), 1)
        self.assertEqual(len(two), 2)
        self.assertEqual(len({u["deployment_id"] for u in two}), 2)
        self.assertEqual({u["version"] for u in two}, {"2.0.0"})
        self.assertTrue(all(u["ecosystem"] == "plain" for u in one + two))

    def test_criterion_18_shared_target_preferred_to_separate_per_deployment_fixes(self):
        state = self.make_state("heron", ["1.0", "2.0", "3.0"], "1.0", ["a", "b", "c"])
        state["advisories"]["vuln"]["ranges"] = [{"introduced": None, "fixed": "2.0"}]
        state["advisories"]["vuln"]["severity"] = 90
        second = dict(state["advisories"]["vuln"], advisory_id="later", severity=90,
                      ranges=[{"introduced": "2.0", "fixed": "3.0"}])
        state["advisories"]["later"] = second
        for did, installed in [("a", "1.0"), ("b", "2.0"), ("c", "2.0")]:
            state["scans"][did]["packages"][0]["version"] = installed
            reconcile(state, 0, deployment_id=did)
        upgrades = select_upgrades(state, 0, 1)
        self.assertEqual(len(upgrades), 3)
        self.assertEqual([u["deployment_id"] for u in upgrades], ["a", "b", "c"])
        self.assertEqual({u["version"] for u in upgrades}, {"3.0"})


if __name__ == "__main__":
    unittest.main()
