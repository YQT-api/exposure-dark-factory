"""Durable mutation/retry boundary; callers hold Store.lock throughout."""
import copy
import json

from .exposures import reconcile, release_for
from .projection import project_scan
from .reads import deployment_object
from .store import state_snapshot
from .validation import APIError

SCAN_LATE_DAYS = 14


def response_bytes(payload): return json.dumps(payload,separators=(",",":")).encode()
def _same_request(previous, current):
    if previous == current: return True
    # Stage 1 retry records omit the ecosystem field.  Migration deliberately
    # preserves those records byte-for-byte, while Stage 2 normalizes the
    # retried request to explicit plain ecosystem before reaching this layer.
    if previous.get("path") != current.get("path"): return False
    old, new = previous.get("body"), current.get("body")
    if not isinstance(old, dict) or not isinstance(new, dict): return False
    if old.keys() != new.keys() - {"ecosystem", "requires"}: return False
    return all(old[key] == new[key] for key in old) and new.get("ecosystem") == "plain" and new.get("requires", []) == []


def replay(store,caller,key,path,body):
    identity_key=json.dumps([caller.identity,key],separators=(",",":")); previous=store.state["idempotency"].get(identity_key)
    if previous is None:return None
    if not _same_request(previous["request"], {"path":path,"body":body}):raise APIError(409,"idempotency_key_reuse","idempotency key reuse")
    return previous["response"]["status"],previous["response"]["body"].encode()


def _scan_source(state, day):
    """State immediately before the report, with same-day requests included."""
    if day >= state["day"]:
        return state
    baseline = state["baseline"]
    native = state["history"][baseline["history_count"]:]
    # max keeps the first tie; walk backwards to pick the last same-day image.
    previous = max((image for image in reversed(native) if image["day"] <= day),
                   key=lambda image: image["day"], default=None)
    return baseline["state"] if previous is None else previous["state"]


def _check_scan_releases(state, body):
    source = _scan_source(state, body["day"])
    for package in body["packages"]:
        if release_for(source, package["ecosystem"], package["package"], package["version"]) is None:
            raise APIError(409, "unknown_release", "Unknown release")


def _apply_scan_view(image, deployment_id, view):
    image["scans"][deployment_id] = view.scan
    image["exposures"] = {key: lifetime for key, lifetime in image["exposures"].items()
                          if lifetime["deployment_id"] != deployment_id} | view.exposures


def _stage_scan(candidate, deployment_id, body):
    day = body["day"]
    if day < candidate["day"]:
        projection = project_scan(candidate, deployment_id, body)
        _apply_scan_view(candidate, deployment_id, projection.current)
        return projection
    candidate["scans"][deployment_id] = {"packages": body["packages"], "last_scan_day": day}
    reconcile(candidate, day, deployment_id=deployment_id)
    return None


def _insert_scan_snapshot(candidate, deployment_id, day, replay_key, projection):
    history = candidate["history"]
    baseline = candidate["baseline"]
    predecessor = projection.previous_history_index
    source = baseline["state"] if predecessor is None else history[predecessor]["state"]
    image = state_snapshot(source)
    image["day"] = day
    record = candidate["idempotency"][replay_key]
    _apply_scan_view(image, deployment_id, projection.inserted)
    image["idempotency"][replay_key] = copy.deepcopy(record)

    # Projection indices refer to the original list, even on an import with
    # out-of-order days. Keep old successes and each image's refusals intact.
    for index, view in projection.later:
        later = history[index]["state"]
        _apply_scan_view(later, deployment_id, view)
        later["idempotency"][replay_key] = copy.deepcopy(record)

    inherited = baseline["history_count"]
    ordered = sorted(history[inherited:], key=lambda entry: entry["day"])
    ordered.insert(projection.insertion_index - inherited, {"day": day, "state": image})
    history[inherited:] = ordered


def _copy_plan_candidate(original):
    """Detach the head and history containers for an append-only plan commit."""
    # Previously published history entries and the baseline image are read-only
    # on this path. Late scans can rewrite history and must take a full copy.
    return {name: value.copy() if name in ("history", "baseline") else copy.deepcopy(value)
            for name, value in original.items()}


def commit_mutation(store, original, caller, key, path, body, day, action=None, *, scan_deployment=None):
    """Run an action on a private candidate, then publish it in one replace."""
    old = replay(store, caller, key, path, body)
    if old is not None:
        return old
    identity_key = json.dumps([caller.identity, key], separators=(",", ":"))
    earliest = original["day"]
    is_scan = scan_deployment is not None
    if is_scan:
        earliest = max(earliest - SCAN_LATE_DAYS, original["scan_floor"])
    projection = None
    try:
        if day < earliest:
            raise APIError(409, "stale_time", "stale time")
        if is_scan:
            _check_scan_releases(original, body)
        candidate = (_copy_plan_candidate(original) if path == "/plans" and not is_scan
                     else copy.deepcopy(original))
        if is_scan:
            projection = _stage_scan(candidate, scan_deployment, body)
            status, payload = 200, {"deployment": deployment_object(candidate, scan_deployment)}
        else:
            status, payload = action(candidate)
    except APIError as error:
        if error.status == 422:
            raise
        status = error.status
        payload = {"error": {"code": error.code, "message": error.message}}
    accepted = 200 <= status < 300
    if accepted:
        candidate["day"] = max(day, original["day"])
    else:
        candidate = copy.deepcopy(original)
    data = response_bytes(payload)
    candidate["idempotency"][identity_key] = {
        "request": {"path": path, "body": copy.deepcopy(body)},
        "response": {"status": status, "body": data.decode()},
    }
    if accepted:
        moments = candidate["moments"]
        moments.append({"day": day, "position": len(moments), "replay_key": identity_key})
        if projection is None:
            candidate["history"].append({"day": day, "state": state_snapshot(candidate)})
        else:
            _insert_scan_snapshot(candidate, scan_deployment, day, identity_key, projection)
    store.replace(candidate)
    return status, data
