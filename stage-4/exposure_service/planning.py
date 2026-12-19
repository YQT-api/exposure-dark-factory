"""Deterministic planning with ecosystem-aware version and slot selection."""
from collections import defaultdict
from functools import cache, cmp_to_key
from itertools import combinations
from .exposures import (accepted_until, deadline, lifetime_with_deadline,
                        release_for, requirement_holds, weight)
from .validation import version, compare_versions


_JOINT_CLOSING_LIMIT = 4
_JOINT_HELPER_LIMIT = 10


def _requirements_checker(state):
    """Index rule 3 once per deployment, with request-local version caches."""
    @cache
    def requirements(key, ver):
        # Preserve release_for's first equivalent match, including aliases.
        rel = release_for(state, *key, ver)
        return tuple(((key[0], req['package']), req['range']['introduced'], req['range']['fixed'])
                     for req in (rel or {}).get('requires', ()))

    @cache
    def holds(dep, low, high, ver):
        return ver is not None and requirement_holds(
            {'range': {'introduced': low, 'fixed': high}}, ver, dep[0])

    @cache
    def installed_graph(did):
        installed = {(p.get('ecosystem', 'plain'), p['package']): p['version']
                     for p in state['scans'].get(did, {}).get('packages', [])}
        incoming = defaultdict(list)
        for parent, ver in installed.items():
            for dep, low, high in requirements(parent, ver):
                incoming[dep].append((parent, low, high))
        return installed, incoming

    def check(did, upgrades):
        installed, incoming = installed_graph(did)
        changed = {(u.get('ecosystem', 'plain'), u['package']): u['version'] for u in upgrades}
        for key, ver in changed.items():
            if key not in installed:
                return False
            # Outgoing edges use the new release, and targets use the post-plan version.
            for dep, low, high in requirements(key, ver):
                if not holds(dep, low, high, changed.get(dep, installed.get(dep))):
                    return False
            # Incoming edges of unchanged parents keep their installed release.
            for parent, low, high in incoming.get(key, ()):
                if parent not in changed and not holds(key, low, high, ver):
                    return False
        return True

    return check


def combined_requirements_hold(state, deployment_id, upgrades):
    return _requirements_checker(state)(deployment_id, upgrades)


def _upgrade(key, target):
    did, eco, pkg = key
    return {'deployment_id': did, 'package': pkg, 'version': target, 'ecosystem': eco}


def _slot_key(upgrade):
    eco = upgrade['ecosystem']
    target = (eco, upgrade['package'], upgrade['version'])
    return target if eco != 'plain' else (*target, upgrade['deployment_id'])


def _oldest_allowed_retry(state, key, opened, criticality, day, options, prior, fits, check):
    """Try releases in version order for each exposure, not for their union."""
    did, eco, _ = key
    exposure_order = sorted(opened, key=lambda aid: (
        -weight(state['advisories'][aid], opened[aid], criticality, day), aid))
    oldest_first = sorted(options, key=cmp_to_key(lambda a, b: compare_versions(a[0], b[0], eco)))
    for aid in exposure_order:
        for _, target, closed in oldest_first:
            if aid not in closed:
                continue
            upgrade = _upgrade(key, target)
            if fits(upgrade) and check(did, prior + [upgrade]):
                return upgrade
    return None


def _row_order(upgrade):
    return (upgrade['deployment_id'], upgrade['package'], upgrade['ecosystem'], upgrade['version'])


def _joint_allowed_set(check, key, closing, options, chosen, prior, paid, remaining):
    """Try up to four closing releases and ten auxiliary targets per exposure.

    Both caps apply in plan-row order after excluding fixed and individually
    unaffordable rows. At most 4 * 2**10 sets are considered, fewest rows
    first. Exhaustion is a bounded miss, not a proof of infeasibility.
    """
    did, eco, pkg = key

    def affordable(upgrade):
        return remaining > 0 or _slot_key(upgrade) in paid

    targets = [_upgrade(key, t) for t in sorted(closing)]
    targets = [u for u in targets if affordable(u)][:_JOINT_CLOSING_LIMIT]
    if not targets:
        return None
    # Requirements never cross ecosystems. Another ecosystem's rows cannot
    # help close this exposure or repair a conflict introduced by its rows.
    helpers = [u for u in options if u['ecosystem'] == eco and u['package'] != pkg
               and (did, eco, u['package']) not in chosen and affordable(u)][:_JOINT_HELPER_LIMIT]
    paid_helpers = {u['package'] for u in helpers if _slot_key(u) in paid}
    max_helpers = min(len(helpers), remaining + len(paid_helpers))
    helper_costs = [(_slot_key(u) not in paid, u['package'], u) for u in helpers]
    for count in range(max_helpers + 1):
        best = None
        for target in targets:
            budget = remaining - (_slot_key(target) not in paid)
            for combo in combinations(helper_costs, count):
                # Distinct packages on one deployment have distinct slot keys.
                if len({package for _, package, _ in combo}) != count:
                    continue
                if budget < count and sum(cost for cost, _, _ in combo) > budget:
                    continue
                additions = [target, *(u for _, _, u in combo)]
                if check(did, prior + additions):
                    # Helpers are row-ordered; inserting a fixed target
                    # preserves lexicographic order, so only the first hit
                    # for each target at this size can win the tie-break.
                    additions.sort(key=_row_order)
                    if best is None or tuple(map(_row_order, additions)) < tuple(map(_row_order, best)):
                        best = additions
                    break
        if best is not None:
            return best
    return None


def select_upgrades(state, day, slots):
    if slots <= 0: return []
    advisories=defaultdict(list); releases=defaultdict(list); lifetimes=defaultdict(dict)

    @cache
    def parsed(eco, raw):
        return version(raw, eco)
    for a in state['advisories'].values():
        if a.get('withdrawn_day') is None: advisories[a.get('ecosystem','plain'),a['package']].append(a)
    for r in state['releases'].values():
        if r['day']<=day and not r.get('yanked',False):
            eco=r.get('ecosystem','plain'); releases[eco,r['package']].append((parsed(eco,r['version']),r['version']))
    for lifetime in state['exposures'].values():
        advisory = state['advisories'][lifetime['advisory_id']]
        if advisory.get('withdrawn_day') is None:
            # Older exports may retain the opening deadline after an amendment.
            if advisory.get('amended_day') is not None:
                lifetime = lifetime_with_deadline(advisory, lifetime)
            key = lifetime['deployment_id'], advisory.get('ecosystem', 'plain'), advisory['package']
            lifetimes[key][advisory['advisory_id']] = lifetime
    @cache
    def newer(eco, pkg, raw):
        current = parsed(eco, raw)
        return tuple((n, t) for n, t in releases[eco, pkg]
                     if compare_versions(n, current, eco) > 0)

    @cache
    def affected_ranges(eco, pkg, target):
        # Classify each target only when a scored package needs it. Reuse
        # parsed bounds across targets and deployments.
        n = parsed(eco, target)
        safe, bad = set(), set()
        for a in advisories[eco, pkg]:
            affected = any(
                (r['introduced'] is None or compare_versions(n, parsed(eco, r['introduced']), eco) >= 0)
                and (r['fixed'] is None or compare_versions(n, parsed(eco, r['fixed']), eco) < 0)
                for r in a['ranges']
            )
            (bad if affected else safe).add(a['advisory_id'])
        return safe, bad

    @cache
    def joint_options(did):
        # Unscored (including accepted-only) packages can still be helpers.
        # Only enumerate their targets on deployments that reach joint search.
        rows = []
        for installed in state['scans'].get(did, {}).get('packages', []):
            eco, pkg = installed.get('ecosystem', 'plain'), installed['package']
            rows.extend(_upgrade((did, eco, pkg), target)
                        for _, target in newer(eco, pkg, installed['version']))
        return sorted(rows, key=_row_order)

    candidates=[]; retry_options={}; criticalities={}
    retry_lifetimes = {}
    has_acceptances = bool(state.get('acceptances'))
    exposure_order = []
    for deployment in state['config']['deployments']:
        did=deployment['deployment_id']
        if day%7 not in deployment['windows'] or any(f['from']<=day<=f['until'] for f in state.get('freezes',{}).get(did,[])): continue
        criticalities[did] = deployment['criticality']
        horizon=next(o for o in range(1,8) if (day+o)%7 in deployment['windows'])
        days = range(day, day + horizon)
        for installed in state['scans'].get(did,{}).get('packages',[]):
            eco, pkg = installed.get('ecosystem', 'plain'), installed['package']
            key = did, eco, pkg
            opened = lifetimes.get(key)
            if not opened:
                continue
            # D12: exclude covered closures for the entire plan. Keep the
            # full open set to distinguish continuous from new exposures.
            uncovered = opened
            if has_acceptances:
                uncovered = {aid: life for aid, life in opened.items()
                             if accepted_until(state, did, aid, day) is None}
            if not uncovered:
                continue
            for aid, lifetime in uncovered.items():
                exposure_order.append((-weight(state['advisories'][aid], lifetime,
                                               criticalities[did], day), did, aid, key))
            values = {}
            for a in advisories[eco, pkg]:
                aid = a['advisory_id']
                score_days = days
                if aid in uncovered:
                    lifetime = uncovered[aid]
                elif aid not in opened:
                    # Re-entry opens on the plan day, but a surviving
                    # pair acceptance still masks each day it covers.
                    lifetime = {'fix_by': deadline(day, a['severity'])}
                    if has_acceptances:
                        score_days = (d for d in days if accepted_until(state, did, aid, d) is None)
                else:
                    continue
                values[aid] = sum(weight(a, lifetime, criticalities[did], d)
                                  for d in score_days) * (1000 + a['likelihood'])
            best, options = None, []
            for n, t in newer(eco, pkg, installed['version']):
                safe, bad = affected_ranges(eco, pkg, t)
                closed = uncovered.keys() & safe
                if not closed: continue
                gain = sum(values[i] for i in closed)
                penalty = sum(values[i] for i in bad - opened.keys())
                score = (gain - penalty, gain, len(closed))
                if best is None or score>best[0] or score==best[0] and compare_versions(n,best[1],eco)<0:
                    best=score,n,t
                options.append((n,t,closed))
            if best is not None:
                retry_options[key] = options
                retry_lifetimes[key] = uncovered
                candidates.append((best[0],did,eco,pkg,best[1],best[2]))

    groups=defaultdict(list)
    for c in candidates:
        score,did,eco,pkg,n,t=c; key=(eco,pkg,t) if eco!='plain' else (eco,did,pkg,t); groups[key].append(c)
    exposure_order.sort()

    check = _requirements_checker(state)
    chosen = {}
    by_deployment = defaultdict(list)
    paid = set()

    def fits(upgrade):
        return _slot_key(upgrade) in paid or len(paid) < slots

    def accept(upgrade):
        did = upgrade['deployment_id']
        chosen[did, upgrade['ecosystem'], upgrade['package']] = upgrade
        by_deployment[did].append(upgrade)
        paid.add(_slot_key(upgrade))

    def ordinary_walk():
        # Removing fixed packages projects the original exposure/candidate
        # data onto the next walk. Per-package scores stay unchanged, but
        # recompute group ranks from the remaining members.
        ranked = []
        for group, members in groups.items():
            active = [c for c in members if c[1:4] not in chosen]
            if not active:
                continue
            active.sort(key=lambda c: c[1])
            score = tuple(sum(c[0][i] for c in active) for i in range(3))
            ranked.append((tuple(-v for v in score), group, active))
        ranked.sort(key=lambda row: row[:2])

        for _, _, members in ranked:
            # Accept eligible original targets before spending slots on
            # divergent retries within this group.
            retries = []
            for _, did, eco, pkg, _, target in members:
                key = did, eco, pkg
                required = _upgrade(key, target)
                if fits(required) and check(did, by_deployment[did] + [required]):
                    accept(required)
                else:
                    retries.append(key)
            for key in retries:
                did = key[0]
                retry = _oldest_allowed_retry(state, key, retry_lifetimes[key], criticalities[did], day,
                                              retry_options[key], by_deployment[did], fits, check)
                if retry is not None:
                    accept(retry)

    # Every restart fixes at least one previously unchosen package.
    while True:
        before = len(chosen)
        ordinary_walk()
        if len(chosen) > before:
            continue
        for _, did, aid, key in exposure_order:
            if key in chosen:
                continue
            closing = [t for _, t, closed in retry_options.get(key, ()) if aid in closed]
            if not closing:
                continue
            additions = _joint_allowed_set(check, key, closing, joint_options(did), chosen,
                                           by_deployment[did], paid, slots - len(paid))
            if additions is not None:
                for upgrade in additions:
                    accept(upgrade)
                break  # Restart the ordinary walk before another joint search.
        else:
            return sorted(chosen.values(), key=_row_order)
