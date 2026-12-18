import copy
import unittest

from exposure_service.exposures import affected, reconcile
from exposure_service.planning import (_oldest_allowed_retry, _requirements_checker,
                                       combined_requirements_hold, select_upgrades)
from exposure_service.validation import version
from tests.test_s1d_planning import deployment, fixture
from tests import test_s2c_slot_plans


class OrdinaryRule3SelectionTests(unittest.TestCase):
    def release(self, state, package, ver, requires=None):
        state['releases'][package + '@' + ver] = {
            'package': package, 'version': ver, 'day': 0,
            'requires': [] if requires is None else requires,
        }

    def advisory(self, state, aid, package):
        state['advisories'][aid] = {
            'advisory_id': aid, 'package': package,
            'ranges': [{'introduced': None, 'fixed': '2.0.0'}],
            'severity': 90, 'likelihood': 0, 'published_day': 0,
            'exploited_day': None,
        }

    def test_rule3_blocked_closing_version_is_skipped_and_unclosable_exposure_passed(self):
        state = fixture([deployment()])
        self.release(state, 'app', '1.0.0')
        self.release(state, 'app', '2.0.0', [{'package': 'lib', 'range': {'introduced': '2.0.0', 'fixed': None}}])
        self.release(state, 'app', '3.0.0')
        self.release(state, 'bad', '1.0.0')
        self.release(state, 'bad', '2.0.0', [{'package': 'missing', 'range': {'introduced': '1.0.0', 'fixed': None}}])
        self.advisory(state, 'app-risk', 'app')
        self.advisory(state, 'bad-risk', 'bad')
        state['scans']['dep'] = {'packages': [
            {'package': 'app', 'version': '1.0.0'},
            {'package': 'lib', 'version': '1.0.0'},
            {'package': 'bad', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0, deployment_id='dep')
        result = select_upgrades(state, 0, 2)
        self.assertEqual(result, [{'deployment_id': 'dep', 'package': 'app', 'version': '3.0.0', 'ecosystem': 'plain'}])
        self.assertNotIn('bad', [u['package'] for u in result])

    def test_oldest_semver_closing_release_wins(self):
        state = fixture([deployment()])
        for ver in ('1.0.0', '2.0.0', '10.0.0'):
            self.release(state, 'app', ver)
        self.advisory(state, 'risk', 'app')
        state['scans']['dep'] = {'packages': [{'package': 'app', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0, deployment_id='dep')
        self.assertEqual(select_upgrades(state, 0, 1)[0]['version'], '2.0.0')

    def test_candidate_is_checked_with_already_selected_upgrades(self):
        state = fixture([deployment()])
        for package in ('app', 'bad'):
            self.release(state, package, '1.0.0')
            self.release(state, package, '2.0.0', ([{'package': 'app', 'range': {'introduced': '2.0.0', 'fixed': None}}] if package == 'bad' else None))
            self.advisory(state, package + '-risk', package)
        state['scans']['dep'] = {'packages': [
            {'package': 'app', 'version': '1.0.0'},
            {'package': 'bad', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0, deployment_id='dep')
        result = select_upgrades(state, 0, 2)
        self.assertEqual(result, [
            {'deployment_id': 'dep', 'package': 'app', 'version': '2.0.0', 'ecosystem': 'plain'},
            {'deployment_id': 'dep', 'package': 'bad', 'version': '2.0.0', 'ecosystem': 'plain'},
        ])

    def test_retry_after_scored_target_rejection_uses_numeric_version_order(self):
        state = fixture([deployment()])
        for ver in ('1.0.0', '10.0.0', '2.0.0'):
            self.release(state, 'app', ver)
        self.release(state, 'app', '20.0.0', [
            {'package': 'missing', 'range': {'introduced': None, 'fixed': None}}])
        self.advisory(state, 'early', 'app')
        self.advisory(state, 'late', 'app')
        state['advisories']['late']['ranges'][0]['fixed'] = '20.0.0'
        state['scans']['dep'] = {'packages': [{'package': 'app', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0, deployment_id='dep')
        self.assertEqual(select_upgrades(state, 0, 1), [
            {'deployment_id': 'dep', 'package': 'app', 'version': '2.0.0', 'ecosystem': 'plain'}])

    def test_retry_cannot_drop_a_previously_selected_upgrade(self):
        state = fixture([deployment()])
        for package in ('app', 'bad'):
            self.release(state, package, '1.0.0')
        self.release(state, 'app', '2.0.0', [
            {'package': 'bad', 'range': {'introduced': None, 'fixed': '3.0.0'}}])
        self.release(state, 'bad', '2.0.0')
        self.release(state, 'bad', '3.0.0')
        for i in range(3):
            self.advisory(state, 'app-' + str(i), 'app')
        self.advisory(state, 'bad-early', 'bad')
        self.advisory(state, 'bad-late', 'bad')
        state['advisories']['bad-late']['ranges'][0]['fixed'] = '3.0.0'
        state['scans']['dep'] = {'packages': [
            {'package': 'app', 'version': '1.0.0'},
            {'package': 'bad', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0, deployment_id='dep')
        # The scored bad target is valid alone, but invalid with mandatory app.
        bad = {'deployment_id': 'dep', 'package': 'bad', 'version': '3.0.0', 'ecosystem': 'plain'}
        app = {'deployment_id': 'dep', 'package': 'app', 'version': '2.0.0', 'ecosystem': 'plain'}
        self.assertTrue(combined_requirements_hold(state, 'dep', [bad]))
        self.assertFalse(combined_requirements_hold(state, 'dep', [app, bad]))
        self.assertEqual(select_upgrades(state, 0, 2), [app, dict(bad, version='2.0.0')])

    def test_oldest_for_a_is_distinct_from_scored_target_for_a_and_b(self):
        state = fixture([deployment()])
        for ver in ('1.0.0', '2.0.0', '3.0.0'):
            self.release(state, 'pkg', ver)
        self.advisory(state, 'A', 'pkg')
        self.advisory(state, 'B', 'pkg')
        state['advisories']['B']['severity'] = 10
        state['advisories']['B']['ranges'][0]['fixed'] = '3.0.0'
        state['scans']['dep'] = {'packages': [{'package': 'pkg', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0)
        opened = {row['advisory_id']: row for row in state['exposures'].values()}
        options = [(version(ver, 'plain'), ver, {aid for aid in opened if not affected(state['advisories'][aid], ver)})
                   for ver in ('3.0.0', '2.0.0')]
        oldest = {'deployment_id': 'dep', 'package': 'pkg', 'version': '2.0.0', 'ecosystem': 'plain'}
        self.assertEqual(_oldest_allowed_retry(state, ('dep', 'plain', 'pkg'), opened, 5, 0,
                                               options, [], lambda _: True, _requirements_checker(state)), oldest)
        self.assertEqual(select_upgrades(state, 0, 1), [dict(oldest, version='3.0.0')])

    def test_retry_prioritizes_an_exposure_not_the_oldest_fix_for_any_exposure(self):
        state = fixture([deployment()])
        for ver in ('1.0.0', '2.0.0', '3.0.0'):
            self.release(state, 'pkg', ver)
        self.release(state, 'pkg', '4.0.0', [
            {'package': 'missing', 'range': {'introduced': None, 'fixed': None}}])
        self.advisory(state, 'A', 'pkg')
        self.advisory(state, 'B', 'pkg')
        state['advisories']['A']['ranges'][0]['fixed'] = '3.0.0'
        state['advisories']['B']['severity'] = 10
        state['advisories']['B']['ranges'].append({'introduced': '3.0.0', 'fixed': '4.0.0'})
        state['scans']['dep'] = {'packages': [{'package': 'pkg', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0)
        expected = {'deployment_id': 'dep', 'package': 'pkg', 'version': '3.0.0', 'ecosystem': 'plain'}
        # Scored 4.0.0 closes both but is blocked; try A before B's older 2.0.0.
        self.assertEqual(select_upgrades(state, 0, 1), [expected])
        state['releases']['pkg@3.0.0']['yanked'] = True
        # Now A has no eligible release, so continue with B.
        self.assertEqual(select_upgrades(state, 0, 1), [dict(expected, version='2.0.0')])

    def test_legacy_fallback_cannot_drop_prior_upgrades(self):
        state = fixture([deployment()])
        for package in ('anchor', 'helper', 'target'):
            self.release(state, package, '1.0.0')
            self.release(state, package, '2.0.0')
        state['releases']['anchor@2.0.0']['requires'] = [
            {'package': 'helper', 'range': {'introduced': None, 'fixed': '2.0.0'}}]
        state['releases']['target@2.0.0']['requires'] = [
            {'package': 'helper', 'range': {'introduced': '2.0.0', 'fixed': None}}]
        for aid in ('anchor-A', 'anchor-B'):
            self.advisory(state, aid, 'anchor')
        self.advisory(state, 'target-A', 'target')
        state['scans']['dep'] = {'packages': [
            {'package': package, 'version': '1.0.0'}
            for package in ('anchor', 'helper', 'target')], 'last_scan_day': 0}
        reconcile(state, 0)
        anchor = {'deployment_id': 'dep', 'package': 'anchor', 'version': '2.0.0', 'ecosystem': 'plain'}
        joint = [dict(anchor, package=package) for package in ('helper', 'target')]
        self.assertTrue(combined_requirements_hold(state, 'dep', joint))
        self.assertFalse(combined_requirements_hold(state, 'dep', [anchor, *joint]))
        self.assertEqual(select_upgrades(state, 0, 3), [anchor])

    def test_joint_fallback_can_use_an_unexposed_non_scored_prerequisite(self):
        state = fixture([deployment()])
        for package in ('helper', 'target'):
            for ver in ('1.0.0', '2.0.0', '3.0.0'):
                self.release(state, package, ver)
        for ver in ('2.0.0', '3.0.0'):
            state['releases']['target@' + ver]['requires'] = [
                {'package': 'helper', 'range': {'introduced': '3.0.0', 'fixed': None}}]
        self.advisory(state, 'risk', 'target')
        state['scans']['dep'] = {'packages': [
            {'package': package, 'version': '1.0.0'}
            for package in ('helper', 'target')], 'last_scan_day': 0}
        reconcile(state, 0)
        # The unexposed helper's legacy scored target is 2.0.0. Searching
        # newer released targets can fix this with helper 3.0.0.
        expanded = [{'deployment_id': 'dep', 'package': package, 'version': ver, 'ecosystem': 'plain'}
                    for package, ver in [('helper', '3.0.0'), ('target', '2.0.0')]]
        self.assertTrue(combined_requirements_hold(state, 'dep', expanded))
        self.assertEqual(select_upgrades(state, 0, 2), expanded)
        self.assertEqual(select_upgrades(state, 0, 1), [])

    def test_joint_helper_target_cap(self):
        state = fixture([deployment()])
        packages = ['a%02d' % i for i in range(12)] + ['target']
        for package in packages:
            for ver in ('1.0.0', '2.0.0'):
                self.release(state, package, ver)
        state['releases']['target@2.0.0']['requires'] = [
            {'package': 'a00', 'range': {'introduced': '2.0.0', 'fixed': None}}]
        self.advisory(state, 'risk', 'target')
        state['scans']['dep'] = {'packages': [
            {'package': package, 'version': '1.0.0'} for package in packages], 'last_scan_day': 0}
        reconcile(state, 0)
        # Closing targets have their own cap; target sorts after all helpers
        # but is still searched. a09 is the tenth helper and a10 is the eleventh.
        requirement = state['releases']['target@2.0.0']['requires'][0]
        requirement['package'] = 'a09'
        self.assertEqual(select_upgrades(state, 0, 13), [
            {'deployment_id': 'dep', 'package': package, 'version': '2.0.0', 'ecosystem': 'plain'}
            for package in ('a09', 'target')])
        requirement['package'] = 'a10'
        legal_but_outside_bound = [
            {'deployment_id': 'dep', 'package': package, 'version': '2.0.0', 'ecosystem': 'plain'}
            for package in ('a10', 'target')]
        self.assertTrue(combined_requirements_hold(state, 'dep', legal_but_outside_bound))
        self.assertEqual(select_upgrades(state, 0, 13), [])

    def test_ordinary_compatibility_and_determinism_without_rule3_block(self):
        state = fixture([deployment('z'), deployment('a')])
        for package, severity in (('alpha', 10), ('zeta', 90), ('beta', 50)):
            for ver in ('1.0.0', '2.0.0', '3.0.0'):
                self.release(state, package, ver)
            self.advisory(state, package + '-risk', package)
            state['advisories'][package + '-risk']['severity'] = severity
        state['scans']['z'] = {'packages': [{'package': 'alpha', 'version': '1.0.0'}], 'last_scan_day': 0}
        state['scans']['a'] = {'packages': [
            {'package': 'zeta', 'version': '1.0.0'},
            {'package': 'beta', 'version': '1.0.0'}], 'last_scan_day': 0}
        reconcile(state, 0)
        before = copy.deepcopy(state)
        first = select_upgrades(state, 0, 3)
        second = select_upgrades(state, 0, 3)
        self.assertEqual(first, [
            {'deployment_id': 'a', 'package': 'beta', 'version': '2.0.0', 'ecosystem': 'plain'},
            {'deployment_id': 'a', 'package': 'zeta', 'version': '2.0.0', 'ecosystem': 'plain'},
            {'deployment_id': 'z', 'package': 'alpha', 'version': '2.0.0', 'ecosystem': 'plain'},
        ])
        self.assertEqual(first, second)
        self.assertEqual(state, before)


class SharedTargetRetryTests(unittest.TestCase):
    def test_split_group_keeps_affordable_original_target_members_first(self):
        for valid, blocked in [('a', 'b'), ('b', 'a')]:
            with self.subTest(valid=valid, blocked=blocked):
                state = test_s2c_slot_plans.SlotSharingTests().make_state(
                    'wren', ['1.0.0', '2.0.0', '3.0.0'], '1.0.0', ['b', 'a'])
                state['releases']['wren/libz@2.0.0']['requires'] = [
                    {'package': 'dep-lib', 'range': {'introduced': '2.0.0', 'fixed': None}}]
                for did, ver in [(valid, '2.0.0'), (blocked, '1.0.0')]:
                    state['scans'][did]['packages'].append(
                        {'package': 'dep-lib', 'version': ver, 'ecosystem': 'wren'})
                original = {'deployment_id': valid, 'package': 'libz', 'version': '2.0.0', 'ecosystem': 'wren'}
                retry = dict(original, deployment_id=blocked, version='3.0.0')
                before = copy.deepcopy(state)
                for slots, expected in [(1, [original]), (2, sorted([original, retry], key=lambda u: u['deployment_id']))]:
                    self.assertEqual(select_upgrades(state, 0, slots), expected)
                    self.assertEqual(select_upgrades(state, 0, slots), expected)
                self.assertEqual(state, before)

    def test_retry_can_join_a_target_paid_by_an_earlier_group_with_no_slots_left(self):
        state = test_s2c_slot_plans.SlotSharingTests().make_state(
            'wren', ['1.0.0', '2.0.0', '3.0.0'], '1.0.0', ['b', 'a'])
        state['scans']['b']['packages'][0]['version'] = '2.0.0'
        state['advisories']['vuln']['severity'] = 10
        state['advisories']['later'] = dict(state['advisories']['vuln'], advisory_id='later', severity=90,
                                          ranges=[{'introduced': '2.0.0', 'fixed': '3.0.0'}])
        # Both releases expose A to a new advisory of equal weight, so A
        # scores 2.0.0 on the version tie-break. B ranks first and pays for 3.0.0.
        state['advisories']['new'] = dict(state['advisories']['later'], advisory_id='new',
                                        ranges=[{'introduced': '3.0.0', 'fixed': None}])
        reconcile(state, 0)
        before = copy.deepcopy(state)
        expected = [{'deployment_id': did, 'package': 'libz', 'version': '3.0.0', 'ecosystem': 'wren'}
                    for did in ('a', 'b')]
        self.assertEqual(select_upgrades(state, 0, 1), expected)
        self.assertEqual(select_upgrades(state, 0, 1), expected)
        self.assertEqual(state, before)


if __name__ == '__main__':
    unittest.main()
