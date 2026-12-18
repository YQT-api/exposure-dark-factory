"""Side-effect-free resource views at the highest accepted day."""
import copy
from .exposures import accepted_until, exposure_object, lifetime_with_deadline, reconcile, weight
from .validation import invalid


def check_history_floor(state, as_of):
    if as_of < state.get("history_floor", 0):
        invalid("as_of is before the reconstructible history")


def state_at(state, as_of):
    """Return the durable end-of-day state for *as_of*."""
    if as_of is None:
        return state
    check_history_floor(state, as_of)
    candidates = [entry for entry in state.get("history", [])
                  if entry["day"] <= as_of]
    # The current day can have config imported independently of recorded
    # request history. Prefer its live state only when no end-of-day snapshot
    # for that exact day exists.
    if as_of == state["day"] and not any(
            entry["day"] == as_of for entry in state.get("history", [])):
        return state
    if not candidates:
        initial = {k: copy.deepcopy(v) for k, v in state.items()
                   if k not in ("history", "history_floor", "acceptances")}
        initial["day"] = 0
        for name in ("releases", "advisories", "scans", "plans", "idempotency",
                     "exposures", "changes", "freezes"):
            initial[name] = {}
        return initial
    return copy.deepcopy(max(enumerate(candidates),
                             key=lambda pair: (pair[1]["day"], pair[0]))[1]["state"])


def _restore_scans(base, timeline, cutoff, records):
    """Undo the effects of omitted scans on the last retained image."""
    view = timeline[-1][1]
    first_omitted = None
    affected = set()
    # Only scans can arrive past the cutoff with a day at or below as_of.
    for index, (moment, _) in enumerate(timeline):
        if moment["position"] >= cutoff:
            path = records[moment["replay_key"]]["request"]["path"]
            if path.endswith("/scans"):
                affected.add(path.split("/")[2])
                if first_omitted is None:
                    first_omitted = index
    if first_omitted is None:
        return view

    # The predecessor of the first omitted scan is still valid. Rebuild
    # private scan and lifetime maps for the affected deployments from there.
    source = timeline[first_omitted - 1][1] if first_omitted else base
    working = {
        "scans": {did: scan for did, scan in source["scans"].items() if did in affected},
        "exposures": {key: life for key, life in source["exposures"].items()
                      if life["deployment_id"] in affected},
    }
    for moment, image in timeline[first_omitted + 1:]:
        if moment["position"] >= cutoff:
            continue
        request = records[moment["replay_key"]]["request"]
        path = request["path"]
        working["advisories"] = image["advisories"]
        if path.endswith("/scans"):
            did = path.split("/")[2]
            if did in affected:
                working["scans"][did] = {"packages": request["body"]["packages"],
                                         "last_scan_day": moment["day"]}
                reconcile(working, moment["day"], deployment_id=did)
        elif path == "/advisories" or path.endswith(("/amendments", "/withdrawal")):
            aid = request["body"]["advisory_id"] if path == "/advisories" else path.split("/")[2]
            reconcile(working, moment["day"], advisory_id=aid)

    return {**view,
            "scans": {did: scan for did, scan in view["scans"].items()
                      if did not in affected} | working["scans"],
            "exposures": {key: life for key, life in view["exposures"].items()
                          if life["deployment_id"] not in affected} | working["exposures"]}


def _prefix_view(state, as_of, cutoff):
    baseline = state["baseline"]
    base = baseline["state"]
    moments = sorted(state["moments"], key=lambda m: (m["day"], m["position"]))
    # Pair native snapshots with effective moments, keeping same-day ties
    # in snapshot order even if an import reordered snapshots across days.
    inherited = baseline["history_count"]
    snapshots = sorted(state["history"][inherited:], key=lambda e: e["day"])
    timeline = [(moment, entry["state"]) for moment, entry in zip(moments, snapshots)]
    last_known = base
    end = 0
    for index, (moment, image) in enumerate(timeline, start=1):
        if moment["position"] < cutoff:
            last_known = image
            if moment["day"] <= as_of:
                end = index

    if end:
        # Unlike scans, acceptances cannot be backdated. The chosen image
        # already has exactly the pair intervals retained through as_of.
        view = _restore_scans(base, timeline[:end], cutoff, state["idempotency"])
    else:
        # Read inherited history with the prefix's clock. Native scans
        # cannot rewrite these snapshots, even at the import boundary.
        view = state_at({**base, "day": last_known["day"],
                         "history": state["history"][:inherited],
                         "history_floor": state["history_floor"]}, as_of)
    # Later retained flags can inform an earlier read. Even a rewritten
    # image still has the advisory knowledge of its own effective moment.
    return view, last_known["advisories"]


def _risk_view(state, as_of, known=None):
    """Select day-read revisions and overlay only the exploit dates learned by the cutoff."""
    cutoff = None
    if known is not None:
        cutoff = next((m["position"] for m in state["moments"] if m["day"] > known), None)
    if cutoff is None:
        view, knowledge = state_at(state, as_of), state["advisories"]
    else:
        view, knowledge = _prefix_view(state, as_of, cutoff)
    if view is state:
        return view
    advisories = dict(view["advisories"])
    for aid, advisory in view["advisories"].items():
        latest = knowledge.get(aid)
        if latest is not None and latest["exploited_day"] is not None:
            advisories[aid] = {**advisory, "exploited_day": latest["exploited_day"]}
    return {**view, "advisories": advisories}


def deployment_object(state, deployment_id):
    deployment = next(d for d in state["config"]["deployments"]
                      if d["deployment_id"] == deployment_id)
    scan = state["scans"].get(deployment_id, {"packages": [], "last_scan_day": None})
    return {**deployment, "packages": sorted(scan["packages"], key=lambda p: (p.get("ecosystem","plain"),p["package"])),
            "last_scan_day": scan["last_scan_day"]}


def list_exposures(state, caller, query, *, as_of=None, known=None):
    limit = int(query.get("limit", ["100"])[0])
    deployment_id = query.get("deployment_id", [None])[0]
    eco_filter = query.get("ecosystem", [None])[0]
    after = tuple(query["after"][0].split("/")) if "after" in query else None
    view = _risk_view(state, as_of, known)
    evaluation_day = as_of if as_of is not None else view["day"]
    allowed = {d["deployment_id"] for d in view["config"]["deployments"]
               if caller.role == "ops" or d["team_id"] == caller.team_id}
    matches = []
    for lifetime in view["exposures"].values():
        did, aid = lifetime["deployment_id"], lifetime["advisory_id"]
        if did not in allowed or deployment_id is not None and did != deployment_id or eco_filter is not None and view["advisories"][aid].get("ecosystem","plain") != eco_filter:
            continue
        if after is not None and (did, aid) <= after:
            continue
        matches.append(lifetime)
    matches.sort(key=lambda e: (e["deployment_id"], e["advisory_id"]))
    return {"exposures": [exposure_object(view, e, evaluation_day) for e in matches[:limit]],
            "has_more": len(matches) > limit}


def summary(state, as_of=None, known=None):
    view = _risk_view(state, as_of, known)
    day = view["day"] if as_of is None else as_of
    criticalities = {d["deployment_id"]: d["criticality"]
                     for d in view["config"]["deployments"]}
    result = {"day": day, "open_exposures": len(view["exposures"]),
              "overdue": 0, "exploited_open": 0, "risk": 0}
    for lifetime in view["exposures"].values():
        did, aid = lifetime["deployment_id"], lifetime["advisory_id"]
        advisory = view["advisories"][aid]
        result["exploited_open"] += (advisory["exploited_day"] is not None
                                     and advisory["exploited_day"] <= day)
        if accepted_until(view, did, aid, day) is not None:
            continue
        lifetime = lifetime_with_deadline(advisory, lifetime)
        result["overdue"] += day > lifetime["fix_by"]
        result["risk"] += weight(advisory, lifetime, criticalities[did], day)
    return result
