"""Open exposure lifetimes and shared numeric membership/risk rules."""
from .validation import version


def affected(advisory, installed):
    value = version(installed)
    return any((r["introduced"] is None or value >= version(r["introduced"]))
               and (r["fixed"] is None or value < version(r["fixed"]))
               for r in advisory["ranges"])


def deadline(opened_day, severity):
    return opened_day + (7 if severity >= 90 else 30 if severity >= 70
                         else 90 if severity >= 40 else 180)


def reconcile(state, day, deployment_id=None, advisory_id=None):
    """Update only lifetimes touched by a successful scan or publication.

    Remaining affected, including across installed-version changes, retains the
    original dates. Closed lifetimes are removed so reopening creates new dates.
    The caller commits this candidate with its mutation and retry response.
    """
    deployments = ([deployment_id] if deployment_id is not None else state["scans"])
    advisories = ([state["advisories"][advisory_id]] if advisory_id is not None
                  else state["advisories"].values())
    for did in deployments:
        packages = {p["package"]: p["version"]
                    for p in state["scans"].get(did, {}).get("packages", [])}
        for advisory in advisories:
            aid = advisory["advisory_id"]
            key = did + "/" + aid
            installed = packages.get(advisory["package"])
            if installed is not None and affected(advisory, installed):
                if key not in state["exposures"]:
                    state["exposures"][key] = {
                        "deployment_id": did, "advisory_id": aid,
                        "opened_day": day, "fix_by": deadline(day, advisory["severity"]),
                    }
            else:
                state["exposures"].pop(key, None)


def exposure_object(state, lifetime):
    advisory = state["advisories"][lifetime["advisory_id"]]
    installed = next(p["version"] for p in state["scans"][lifetime["deployment_id"]]["packages"]
                     if p["package"] == advisory["package"])
    exploited_day = advisory["exploited_day"]
    return {**lifetime, "package": advisory["package"], "version": installed,
            "exploited": exploited_day is not None and exploited_day <= state["day"],
            "overdue": state["day"] > lifetime["fix_by"]}


def weight(advisory, lifetime, criticality, day):
    exploited_day = advisory["exploited_day"]
    return (criticality * advisory["severity"]
            * (10 if exploited_day is not None and exploited_day <= day else 1)
            * (5 if day > lifetime["fix_by"] else 1))
