"""Deterministic, one-slot-per-package planning without changing fleet state."""
from collections import defaultdict

from .exposures import affected, deadline, weight
from .validation import version


def select_upgrades(state, day, slots):
    """Rank total avoided risk until the next window, including target hazards.

    Future slot budgets and future feed events are unknown. Treat the next
    maintenance window as the next opportunity to spend a slot on this pair.
    All arithmetic is integral; IDs and numeric versions settle every tie.
    Even a negative net benefit remains eligible if it closes an open exposure:
    filling available slots is a hard rule, independent of the heuristic.
    """
    if slots == 0:
        return []
    advisories = defaultdict(list)
    releases = defaultdict(list)
    lifetimes = defaultdict(dict)
    for advisory in state["advisories"].values():
        advisories[advisory["package"]].append(advisory)
    for release in state["releases"].values():
        if release["day"] <= day:
            releases[release["package"]].append((version(release["version"]), release["version"]))
    for lifetime in state["exposures"].values():
        advisory = state["advisories"][lifetime["advisory_id"]]
        lifetimes[lifetime["deployment_id"], advisory["package"]][advisory["advisory_id"]] = lifetime

    # Range membership is shared across deployments running the same package.
    target_ranges = {}
    candidates = []
    for deployment in state["config"]["deployments"]:
        did = deployment["deployment_id"]
        if day % 7 not in deployment["windows"]:
            continue
        horizon = next(offset for offset in range(1, 8)
                       if (day + offset) % 7 in deployment["windows"])
        for installed in state["scans"].get(did, {}).get("packages", []):
            pkg = installed["package"]
            open_exposures = lifetimes[did, pkg]
            if not open_exposures:
                continue
            if pkg not in target_ranges:
                target_ranges[pkg] = [
                    (numeric, text, {a["advisory_id"] for a in advisories[pkg] if affected(a, text)})
                    for numeric, text in releases[pkg]]
            values = {}
            for advisory in advisories[pkg]:
                aid = advisory["advisory_id"]
                lifetime = open_exposures.get(aid, {"fix_by": deadline(day, advisory["severity"])})
                values[aid] = sum(weight(advisory, lifetime, deployment["criticality"], d)
                                  for d in range(day, day + horizon)) * (1000 + advisory["likelihood"])
            best = None
            current = version(installed["version"])
            for numeric, text, affected_ids in target_ranges[pkg]:
                if numeric <= current:
                    continue
                closed = open_exposures.keys() - affected_ids
                if not closed:
                    continue
                removed = sum(values[aid] for aid in closed)
                introduced = sum(values[aid] for aid in affected_ids - open_exposures.keys())
                score = (removed - introduced, removed, len(closed))
                if (best is None or score > best[0]
                        or score == best[0] and numeric < best[1]):
                    best = score, numeric, text
            if best is not None:
                score, _, target = best
                candidates.append((score, did, pkg, target))
    candidates.sort(key=lambda item: (-item[0][0], -item[0][1], -item[0][2], item[1], item[2]))
    chosen = sorted(candidates[:slots], key=lambda item: (item[1], item[2]))
    return [{"deployment_id": did, "package": pkg, "version": target}
            for _, did, pkg, target in chosen]
