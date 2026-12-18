"""Durable mutation/retry boundary; callers hold Store.lock throughout."""
import json, copy
from .validation import APIError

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
def commit_mutation(store,original,caller,key,path,body,day,action):
    old=replay(store,caller,key,path,body)
    if old is not None:return old
    identity_key=json.dumps([caller.identity,key],separators=(",",":")); request={"path":path,"body":body}; backup=copy.deepcopy(original)
    try:
        if day<original["day"]: raise APIError(409,"stale_time","stale time")
        status,payload=action(); original["day"]=max(day,original["day"])
    except APIError as error:
        original.clear();original.update(backup)
        if error.status==422:raise
        status=error.status;payload={"error":{"code":error.code,"message":error.message}}
    candidate=copy.deepcopy(original);data=response_bytes(payload)
    candidate["idempotency"][identity_key]={"request":request,"response":{"status":status,"body":data.decode()}}
    if status < 400 and candidate != backup:
        snap={k:copy.deepcopy(v) for k,v in candidate.items() if k not in ("history","history_floor")}
        candidate["history"].append({"day":candidate["day"],"state":snap})
    try:
        store.replace(candidate)
    except OSError:
        if store.state is candidate:
            original.clear(); original.update(candidate)
        else:
            original.clear();original.update(backup)
        raise
    original.clear();original.update(backup)
    return status,data
