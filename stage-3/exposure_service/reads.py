"""Side-effect-free resource views at the highest accepted day."""
import copy
from .exposures import exposure_object, weight
from .validation import invalid


def state_at(state, as_of):
    """Return the durable end-of-day state for *as_of*."""
    if as_of is None:
        return state
    floor = state.get("history_floor", 0)
    if as_of < floor:
        invalid("as_of is before the reconstructible history")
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
                   if k not in ("history", "history_floor")}
        initial["day"] = 0
        for name in ("releases", "advisories", "scans", "plans", "idempotency",
                     "exposures", "changes", "freezes"):
            initial[name] = {}
        return initial
    return copy.deepcopy(max(enumerate(candidates),
                             key=lambda pair: (pair[1]["day"], pair[0]))[1]["state"])


def deployment_object(state, deployment_id):
    deployment = next(d for d in state["config"]["deployments"]
                      if d["deployment_id"] == deployment_id)
    scan = state["scans"].get(deployment_id, {"packages": [], "last_scan_day": None})
    return {**deployment, "packages": sorted(scan["packages"], key=lambda p: (p.get("ecosystem","plain"),p["package"])),
            "last_scan_day": scan["last_scan_day"]}


def list_exposures(state, caller, query):
    limit = int(query.get("limit", ["100"])[0])
    deployment_id = query.get("deployment_id", [None])[0]
    eco_filter = query.get("ecosystem", [None])[0]
    after = tuple(query["after"][0].split("/")) if "after" in query else None
    as_of = int(query["as_of"][0]) if "as_of" in query else None
    view = state_at(state, as_of)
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


def summary(state, as_of=None):
    view = state_at(state, as_of)
    day = view["day"] if as_of is None else as_of
    criticalities = {d["deployment_id"]: d["criticality"]
                     for d in view["config"]["deployments"]}
    result = {"day": day, "open_exposures": len(view["exposures"]),
              "overdue": 0, "exploited_open": 0, "risk": 0}
    for lifetime in view["exposures"].values():
        advisory = view["advisories"][lifetime["advisory_id"]]
        result["overdue"] += day > lifetime["fix_by"]
        result["exploited_open"] += (advisory["exploited_day"] is not None
                                     and advisory["exploited_day"] <= day)
        result["risk"] += weight(advisory, lifetime,
                                 criticalities[lifetime["deployment_id"]], day)
    return result
