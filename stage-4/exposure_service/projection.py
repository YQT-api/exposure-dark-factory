"""Project one scan onto the effective timeline without publishing it."""
from bisect import bisect_right
from copy import deepcopy
from dataclasses import dataclass

from .exposures import reconcile


@dataclass(frozen=True)
class ScanView:
    scan: dict
    exposures: dict


@dataclass(frozen=True)
class ScanProjection:
    highest_day: int
    insertion_index: int
    previous_history_index: int | None
    inserted: ScanView
    later: tuple[tuple[int, ScanView], ...]
    current: ScanView


def _moment_key(moment):
    return moment["day"], moment["position"]


def project_scan(state, deployment_id, report):
    """Project a normalized scan body at the next acceptance position.

    The caller supplies a coherent format-2 state and handles admission.
    Each view owns the target deployment's scan and open lifetimes only.
    ``insertion_index`` is the slot in effective history, including the
    inherited prefix. ``previous_history_index`` identifies the source image
    for the insertion (None means baseline). ``later`` pairs original history
    indices with their replacements, in effective order. Other fields in
    those images, replay prefixes, and response serialization are left to
    the caller.
    """
    baseline = state["baseline"]
    inherited = baseline["history_count"]
    history = state["history"]
    moments = sorted(state["moments"], key=_moment_key)
    # Native snapshots pair with effective moments, preserving order for
    # snapshots of the same day. Inherited snapshots are already accounted
    # for by the baseline, even on the insertion day.
    indices = sorted(range(inherited, len(history)), key=lambda i: history[i]["day"])
    day = report["day"]
    offset = bisect_right(moments, (day, len(moments)), key=_moment_key)
    previous = indices[offset - 1] if offset else None
    before = baseline["state"] if previous is None else history[previous]["state"]

    # Reconciliation only reads scans and advisory revisions. Its lifetime
    # writes go to this private map for the target deployment.
    working = {
        "advisories": before["advisories"],
        "scans": {deployment_id: {"packages": report["packages"], "last_scan_day": day}},
        "exposures": {key: dict(lifetime) for key, lifetime in before["exposures"].items()
                      if lifetime["deployment_id"] == deployment_id},
    }

    def view():
        return ScanView(deepcopy(working["scans"][deployment_id]), deepcopy(working["exposures"]))

    reconcile(working, day, deployment_id=deployment_id)
    inserted = view()
    later = []
    scan_path = f"/deployments/{deployment_id}/scans"
    for index, moment in zip(indices[offset:], moments[offset:]):
        working["advisories"] = history[index]["state"]["advisories"]
        request = state["idempotency"][moment["replay_key"]]["request"]
        path = request["path"]
        if path == scan_path:
            working["scans"][deployment_id] = {
                "packages": request["body"]["packages"], "last_scan_day": moment["day"],
            }
        # Other deployments' scans and unrelated mutations cannot alter a
        # match for the target. Plans and original responses are never run.
        if path == scan_path or path == "/advisories" or path.startswith("/advisories/"):
            reconcile(working, moment["day"], deployment_id=deployment_id)
        later.append((index, view()))

    return ScanProjection(max(state["day"], day), inherited + offset, previous,
                          inserted, tuple(later), view())
