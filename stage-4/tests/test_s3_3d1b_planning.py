import copy
import unittest
from unittest.mock import patch

from exposure_service import planning
from tests.test_s1d_planning import advisory, deployment, fixture, release, scan


OLD = '1.0.0'
FIX = '2.0.0'
LATER = '3.0.0'


def row(pkg, ver=FIX, did='dep', eco='plain'):
    return {'deployment_id': did, 'package': pkg, 'version': ver, 'ecosystem': eco}


def req(pkg, low=FIX, high=None):
    return {'package': pkg, 'range': {'introduced': low, 'fixed': high}}


def target(state, pkg, ver=FIX, *requires, eco='plain', day=0, yanked=False):
    release(state, pkg, ver, day)
    item = state['releases'].pop(pkg + '@' + ver)
    state['releases'][eco + '/' + pkg + '@' + ver] = dict(
        item, requires=list(requires), ecosystem=eco, yanked=yanked)


def installed(state, *packages, did='dep', eco='plain', upgrades=()):
    scan(state, did, [{'package': pkg, 'version': FIX if pkg in upgrades else OLD,
                       'ecosystem': eco} for pkg in packages])


def risk(state, pkg, aid=None, eco='plain', **kwargs):
    aid = aid or pkg
    advisory(state, aid, pkg, **kwargs)
    state['advisories'][aid]['ecosystem'] = eco


class JointPlanningTests(unittest.TestCase):
    def test_first_closable_exposure_precedes_higher_scoring_group(self):
        state = fixture([deployment()])
        target(state, 'blocked', FIX, req('not-installed'))
        target(state, 'not-installed')
        risk(state, 'blocked', severity=100)
        for pkg in ('earlier', 'later'):
            helper = pkg + '-helper'
            target(state, pkg, FIX, req(helper))
            target(state, helper)
        risk(state, 'earlier', severity=80)
        # Both later exposures rank below earlier individually, but their
        # aggregate scored group ranks first (and would win the old sweep).
        for aid in ('later-a', 'later-b'):
            risk(state, 'later', aid, severity=70)
        installed(state, 'later', 'later-helper', 'blocked', 'earlier-helper', 'earlier')
        expected = [row('earlier'), row('earlier-helper')]
        self.assertEqual(planning.select_upgrades(state, 0, 2), expected)
        self.assertTrue(planning.combined_requirements_hold(state, 'dep', expected))

    def test_fewest_rows_then_stable_row_order(self):
        state = fixture([deployment()])
        target(state, 'app', FIX, req('a'), req('b'))
        target(state, 'app', LATER, req('b'))
        target(state, 'app', '4.0.0', req('a'))
        target(state, 'app', '5.0.0', day=1)
        target(state, 'app', '6.0.0', yanked=True)
        for pkg in ('a', 'b'):
            for ver in (LATER, FIX):
                target(state, pkg, ver)
        risk(state, 'app')
        installed(state, 'b', 'app', 'a')
        large = [row('a'), row('app'), row('b')]
        alternative = [row('app', LATER), row('b')]
        expected = [row('a'), row('app', '4.0.0')]
        for candidate in (large, alternative, expected, [row('a', LATER), expected[1]]):
            self.assertTrue(planning.combined_requirements_hold(state, 'dep', candidate))
        self.assertEqual(planning.select_upgrades(state, 0, 3), expected)
        # Neither input release order nor scan order decides equal-size sets.
        state['releases'] = dict(reversed(list(state['releases'].items())))
        state['scans']['dep']['packages'].reverse()
        self.assertEqual(planning.select_upgrades(state, 0, 3), expected)

    def test_closing_target_cap(self):
        state = fixture([deployment()])
        for major in range(2, 6):
            target(state, 'app', f'{major}.0.0', req('missing'))
        target(state, 'app', '6.0.0', req('helper'))
        target(state, 'helper')
        risk(state, 'app')
        installed(state, 'app', 'helper')
        expected = [row('app', '6.0.0'), row('helper')]
        self.assertTrue(planning.combined_requirements_hold(state, 'dep', expected))
        self.assertEqual(planning.select_upgrades(state, 0, 2), [])
        del state['releases']['plain/app@5.0.0']
        self.assertEqual(planning.select_upgrades(state, 0, 2), expected)

    def test_joint_shares_both_targets_with_no_free_slots(self):
        state = fixture([deployment(did) for did in ('c', 'b', 'a')])
        target(state, 'app', FIX, req('helper'), eco='wren')
        target(state, 'helper', FIX, req('app'), eco='wren')
        for pkg in ('app', 'helper'):
            risk(state, pkg, eco='wren')
        installed(state, 'app', 'helper', did='a', eco='wren', upgrades=('helper',))
        installed(state, 'app', 'helper', did='b', eco='wren')
        installed(state, 'app', 'helper', did='c', eco='wren', upgrades=('app',))
        expected = [row(pkg, did=did, eco='wren') for did, pkg in
                    [('a', 'app'), ('b', 'app'), ('b', 'helper'), ('c', 'helper')]]
        for addition in expected[1:3]:
            self.assertFalse(planning.combined_requirements_hold(state, 'b', [addition]))
        self.assertTrue(planning.combined_requirements_hold(state, 'b', expected[1:3]))
        self.assertEqual(planning.select_upgrades(state, 0, 2), expected)
        self.assertEqual(planning.select_upgrades(state, 0, 1), expected[:1])


class RepeatedWalkTests(unittest.TestCase):
    def test_later_ordinary_addition_reopens_earlier_rejection(self):
        state = fixture([deployment()])
        for ver in (FIX, LATER):
            target(state, 'app', ver, req('helper'))
        target(state, 'helper')
        risk(state, 'app', 'early')
        risk(state, 'app', 'late', fixed=LATER, severity=50)
        risk(state, 'helper', severity=10)
        installed(state, 'app', 'helper')
        expected = [row('app', LATER), row('helper')]
        self.assertFalse(planning.combined_requirements_hold(state, 'dep', expected[:1]))
        self.assertTrue(planning.combined_requirements_hold(state, 'dep', expected))
        # A joint fallback must not be used to retry this earlier rejection:
        # the new ordinary walk actually takes the aggregate-scored 3.0.0.
        with patch.object(planning, '_joint_allowed_set', side_effect=AssertionError('unexpected joint search')):
            self.assertEqual(planning.select_upgrades(state, 0, 2), expected)

    def test_joint_addition_restarts_ordinary_walk_and_stops_with_spare_slots(self):
        state = fixture([deployment()])
        target(state, 'app', FIX, req('helper'))
        target(state, 'helper', FIX, req('app'))
        for ver in (FIX, LATER):
            target(state, 'follower', ver, req('app'))
        target(state, 'blocked', FIX, req('missing'))
        risk(state, 'app', severity=95)
        risk(state, 'follower', 'early')
        risk(state, 'follower', 'late', fixed=LATER, severity=50)
        risk(state, 'blocked', severity=10)
        installed(state, 'follower', 'helper', 'blocked', 'app')
        before = copy.deepcopy(state)
        expected = [row('app'), row('follower', LATER), row('helper')]
        self.assertFalse(planning.combined_requirements_hold(state, 'dep', expected[1:2]))
        self.assertTrue(planning.combined_requirements_hold(state, 'dep', expected))
        # First joint set is app + helper. If we searched jointly again
        # instead of restarting ordinary scoring, follower would get 2.0.0.
        self.assertEqual(planning.select_upgrades(state, 0, 4), expected)
        self.assertEqual(planning.select_upgrades(state, 0, 4), expected)
        self.assertIn('dep/blocked', state['exposures'])
        self.assertEqual(state, before)


if __name__ == '__main__':
    unittest.main()
