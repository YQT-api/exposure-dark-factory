"""Deterministic checks for the D2 performance fixtures (no timing gate here)."""
from collections import Counter
import copy
from itertools import combinations
import unittest
from unittest.mock import patch

from exposure_service import planning
from exposure_service.exposures import release_for, requirement_holds
from tests.s3_3d2_audit import DAY, WORKLOADS, fixture, verify


class PlanningAuditTests(unittest.TestCase):
    def test_complete_outputs_and_selection_paths(self):
        for name in WORKLOADS:
            with self.subTest(workload=name):
                state, slots, expected, unresolved = fixture(name)
                before = copy.deepcopy(state)
                joint = planning._joint_allowed_set
                successes = []

                def observe(check, key, closing, options, chosen, prior, paid, remaining):
                    result = joint(check, key, closing, options, chosen, prior, paid, remaining)
                    if result is not None:
                        successes.append((key[0], tuple(u['package'] for u in result)))
                    return result

                with patch.object(planning, '_joint_allowed_set', side_effect=observe) as fallback:
                    upgrades = planning.select_upgrades(state, DAY, slots)
                    self.assertEqual(state, before)
                    self.assertEqual(planning.select_upgrades(state, DAY, slots), upgrades)
                    self.assertEqual(state, before)
                verify(name, state, slots, upgrades, expected, unresolved)
                if name == 'ordinary':
                    # No valid joint sets after the four slots are filled.
                    self.assertEqual(successes, [])
                    self.assertTrue(all(call.args[-1] == 0 for call in fallback.call_args_list))
                elif name == 'mixed':
                    # No follower ever comes from fallback. Its 3.0.0 row must
                    # come from the aggregate-scored ordinary restart.
                    self.assertEqual(Counter(successes), {
                        (did, ('app', 'helper')): 2 for did in state['scans']})
                else:
                    self.assertEqual(fallback.call_count, 2 * len(state['scans']))
                    self.assertEqual(successes, [])

    def test_stalled_frontier_work_is_bounded(self):
        state, slots, expected, _ = fixture('stalled')
        joint = planning._joint_allowed_set
        visits, generated, checked = Counter(), Counter(), Counter()
        active = None

        def count_combinations(items, count):
            for combo in combinations(items, count):
                generated[active] += 1
                yield combo

        def observe(check, key, closing, options, chosen, prior, paid, remaining):
            nonlocal active
            active = key[0]
            visits[active] += 1
            self.assertEqual(len(set(closing)), 4)
            helpers = [u for u in options if u['package'] != key[2]]
            self.assertEqual(len(helpers), 10)
            self.assertEqual(len({u['package'] for u in helpers}), 10)
            self.assertEqual((remaining, prior, paid), (11, [], set()))

            def count_check(did, rows):
                checked[did] += 1
                return check(did, rows)

            return joint(count_check, key, closing, options, chosen, prior, paid, remaining)

        with patch.object(planning, '_joint_allowed_set', side_effect=observe), \
             patch.object(planning, 'combinations', count_combinations), \
             patch.object(planning, 'release_for', wraps=release_for) as releases, \
             patch.object(planning, 'requirement_holds', wraps=requirement_holds) as comparisons:
            self.assertEqual(planning.select_upgrades(state, DAY, slots), expected)
        self.assertEqual(visits, {did: 1 for did in state['scans']})
        # Every candidate reaches rule 3: no duplicate helpers or slot filtering.
        frontier = {did: 4 * 2**10 for did in state['scans']}
        self.assertEqual(generated, frontier)
        self.assertEqual(checked, frontier)
        # The same catalog and installed versions are shared fleet-wide.
        # No release lookup or range comparison repeats for another candidate.
        self.assertEqual(releases.call_count, 34)
        self.assertLessEqual(comparisons.call_count, 4)


if __name__ == '__main__':
    unittest.main()
