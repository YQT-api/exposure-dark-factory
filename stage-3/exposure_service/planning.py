"""Deterministic planning with ecosystem-aware version and slot selection."""
from collections import defaultdict
from functools import cache, cmp_to_key
from itertools import combinations
from .exposures import affected, deadline, weight, release_for, requirement_holds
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
    for a in state['advisories'].values(): advisories[a.get('ecosystem','plain'),a['package']].append(a)
    for r in state['releases'].values():
        if r['day']<=day and not r.get('yanked',False):
            eco=r.get('ecosystem','plain'); releases[eco,r['package']].append((version(r['version'],eco),r['version']))
    for l in state['exposures'].values():
        a=state['advisories'][l['advisory_id']]; lifetimes[l['deployment_id'],a.get('ecosystem','plain'),a['package']][a['advisory_id']]=l
    ranges={}; candidates=[]; retry_options={}; criticalities={}
    joint_options = defaultdict(list)
    exposure_order = []
    for deployment in state['config']['deployments']:
        did=deployment['deployment_id']
        if day%7 not in deployment['windows'] or any(f['from']<=day<=f['until'] for f in state.get('freezes',{}).get(did,[])): continue
        criticalities[did] = deployment['criticality']
        horizon=next(o for o in range(1,8) if (day+o)%7 in deployment['windows'])
        for installed in state['scans'].get(did,{}).get('packages',[]):
            eco=installed.get('ecosystem','plain'); pkg=installed['package']; pair=eco,pkg; opened=lifetimes[did,eco,pkg]
            key = did, eco, pkg
            for aid, lifetime in opened.items():
                exposure_order.append((-weight(state['advisories'][aid], lifetime,
                                               criticalities[did], day), did, aid, key))
            if pair not in ranges:
                ranges[pair]=[(n,t,{a['advisory_id'] for a in advisories[pair] if not affected(a,t)},{a['advisory_id'] for a in advisories[pair] if affected(a,t)}) for n,t in releases[pair]]
            values={a['advisory_id']:sum(weight(a,opened.get(a['advisory_id'],{'fix_by':deadline(day,a['severity'])}),deployment['criticality'],d) for d in range(day,day+horizon))*(1000+a['likelihood']) for a in advisories[pair]}
            current=version(installed['version'],eco); best=None; options=[]
            for n,t,safe,bad in ranges[pair]:
                if compare_versions(n,current,eco)<=0: continue
                joint_options[did].append(_upgrade(key, t))
                closed=opened.keys()&safe
                if not closed: continue
                score=(sum(values[i] for i in closed)-sum(values[i] for i in bad-opened.keys()),sum(values[i] for i in closed),len(closed))
                if best is None or score>best[0] or score==best[0] and compare_versions(n,best[1],eco)<0:
                    best=score,n,t
                options.append((n,t,closed))
            if best is not None:
                retry_options[did,eco,pkg] = options
                candidates.append((best[0],did,eco,pkg,best[1],best[2]))

    groups=defaultdict(list)
    for c in candidates:
        score,did,eco,pkg,n,t=c; key=(eco,pkg,t) if eco!='plain' else (eco,did,pkg,t); groups[key].append(c)
    exposure_order.sort()
    for options in joint_options.values():
        options.sort(key=_row_order)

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
                retry = _oldest_allowed_retry(state, key, lifetimes[key], criticalities[did], day,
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
            additions = _joint_allowed_set(check, key, closing, joint_options[did], chosen,
                                           by_deployment[did], paid, slots - len(paid))
            if additions is not None:
                for upgrade in additions:
                    accept(upgrade)
                break  # Restart the ordinary walk before another joint search.
        else:
            return sorted(chosen.values(), key=_row_order)
