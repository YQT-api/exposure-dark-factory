"""Exercise the full fixture and durable determinism without wall-clock assertions."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tests import s4_e2_scale as scale


class ScaleFixtureTests(unittest.TestCase):
    def test_native_history_and_fresh_durable_plans(self):
        with TemporaryDirectory(prefix='test-s4e2a-') as tmp:
            directory = Path(tmp)
            source = directory / 'pre-plan.json'
            baseline = scale.build(source)
            counts = scale.verify_fleet(baseline)
            self.assertEqual(counts['accepted'], 1)
            scale.verify_controls(baseline)
            first, _, _, facts = scale.sample(source, directory / 'first.json', baseline, 'first')
            second, _, _, second_facts = scale.sample(source, directory / 'second.json', baseline, 'second')
            self.assertEqual(first, second)
            for facts_for_store in (facts, second_facts):
                self.assertEqual(facts_for_store['slots'], (2, 1))
                for kind in ('moments', 'snapshots'):
                    before, after = facts_for_store[kind]
                    self.assertEqual(after, before + 1)
