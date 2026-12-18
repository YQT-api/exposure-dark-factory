"""Deterministic planning with ecosystem-aware version and slot selection."""
from collections import defaultdict

from .exposures import affected, deadline, weight
from .validation import version, compare_versions


def select_upgrades(state, day, slots):
    """Return upgrades without mutating state; shared ecosystems consume one slot."""
    if slots == 0:
        return []
    advisories = defaultdict(list)
    releases = defaultdict(list)
    lifetimes = defaultdict(dict)
    for advisory in state["advisories"].values():
        eco = advisory.get("ecosystem", "plain")
        advisories[eco, advisory["package"]].append(advisory)
    for release in state["releases"].values():
        if release["day"] <= day and not release.get("yanked", False):
            eco = release.get("ecosystem", "plain")
            text = release["version"]
            releases[eco, release["package"]].append((version(text, eco), text))
    for lifetime in state["exposures"].values():
        advisory = state["advisories"][lifetime["advisory_id"]]
        key = (lifetime["deployment_id"], advisory.get("ecosystem", "plain"),
               advisory["package"])
        lifetimes[key][advisory["advisory_id"]] = lifetime

    target_ranges = {}
    candidates = []
    for deployment in state["config"]["deployments"]:
        did = deployment["deployment_id"]
        if day % 7 not in deployment["windows"] or any(f["from"] <= day <= f["until"] for f in state.get("freezes", {}).get(did, [])):
            continue
        horizon = next(offset for offset in range(1, 8)
                       if (day + offset) % 7 in deployment["windows"])
        for installed in state["scans"].get(did, {}).get("packages", []):
            eco = installed.get("ecosystem", "plain")
            pkg = installed["package"]
            pair = eco, pkg
            open_exposures = lifetimes[did, eco, pkg]
            if not open_exposures:
                continue
            if pair not in target_ranges:
                target_ranges[pair] = [
                    (numeric, text,
                     {a["advisory_id"] for a in advisories[pair]
                      if not affected(a, text)},
                     {a["advisory_id"] for a in advisories[pair]
                      if affected(a, text)})
                    for numeric, text in releases[pair]]
            values = {}
            for advisory in advisories[pair]:
                aid = advisory["advisory_id"]
                lifetime = open_exposures.get(aid, {"fix_by": deadline(day, advisory["severity"])})
                values[aid] = sum(weight(advisory, lifetime, deployment["criticality"], d)
                                  for d in range(day, day + horizon)) * (1000 + advisory["likelihood"])
            best = None
            current = version(installed["version"], eco)
            for numeric, text, safe_ids, affected_ids in target_ranges[pair]:
                if (compare_versions(numeric, current, eco) <= 0 if eco != "crane"
                        else compare_versions(numeric, current, eco) <= 0):
                    continue
                closed = open_exposures.keys() & safe_ids
                if not closed:
                    continue
                removed = sum(values[aid] for aid in closed)
                introduced = sum(values[aid] for aid in affected_ids - open_exposures.keys())
                score = (removed - introduced, removed, len(closed))
                if (best is None or score > best[0] or
                        score == best[0] and compare_versions(numeric, best[1], eco) < 0):
                    best = score, numeric, text
            if best is not None:
                score, _, target = best
                candidates.append((score, did, eco, pkg, target))

    groups = defaultdict(list)
    for candidate in candidates:
        score, did, eco, pkg, target = candidate
        key = (eco, pkg, target) if eco != "plain" else (eco, did, pkg, target)
        groups[key].append(candidate)
    ranked = []
    for key, members in groups.items():
        total = sum(m[0][0] for m in members)
        removed = sum(m[0][1] for m in members)
        count = sum(m[0][2] for m in members)
        ids = tuple(sorted(m[1] for m in members))
        ranked.append(((total, removed, count), key, ids, members))
    ranked.sort(key=lambda item: (-item[0][0], -item[0][1], -item[0][2], item[1], item[2]))
    chosen = []
    for _, _, _, members in ranked:
        if len(chosen) >= slots:
            break
        chosen.extend(members)
    chosen.sort(key=lambda item: (item[1], item[3]))
    return [{"deployment_id": did, "package": pkg, "version": target,
             "ecosystem": eco}
            for _, did, eco, pkg, target in chosen]
