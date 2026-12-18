"""Side-effect-free resource views at the highest accepted day."""
from .exposures import exposure_object, weight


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
    allowed = {d["deployment_id"] for d in state["config"]["deployments"]
               if caller.role == "ops" or d["team_id"] == caller.team_id}
    matches = []
    for lifetime in state["exposures"].values():
        did, aid = lifetime["deployment_id"], lifetime["advisory_id"]
        if did not in allowed or deployment_id is not None and did != deployment_id or eco_filter is not None and state["advisories"][aid].get("ecosystem","plain") != eco_filter:
            continue
        if after is not None and (did, aid) <= after:
            continue
        matches.append(lifetime)
    matches.sort(key=lambda e: (e["deployment_id"], e["advisory_id"]))
    return {"exposures": [exposure_object(state, e) for e in matches[:limit]],
            "has_more": len(matches) > limit}


def summary(state):
    criticalities = {d["deployment_id"]: d["criticality"]
                     for d in state["config"]["deployments"]}
    result = {"day": state["day"], "open_exposures": len(state["exposures"]),
              "overdue": 0, "exploited_open": 0, "risk": 0}
    for lifetime in state["exposures"].values():
        advisory = state["advisories"][lifetime["advisory_id"]]
        result["overdue"] += state["day"] > lifetime["fix_by"]
        result["exploited_open"] += (advisory["exploited_day"] is not None
                                     and advisory["exploited_day"] <= state["day"])
        result["risk"] += weight(advisory, lifetime,
                                 criticalities[lifetime["deployment_id"]], state["day"])
    return result
