"""Locked state with durable atomic replacement before publication."""
import copy, json, os, tempfile, threading
from pathlib import Path
from .validation import APIError, reset_config, invalid, identifier, package, version, version_range, integer, ecosystem

COLLECTIONS = ("releases", "advisories", "scans", "plans", "idempotency", "exposures", "changes", "freezes")

def initial_state(config=None):
    return {"format": 1, "config": config, "day": 0,
            "token_history": [] if config is None else
                [config[key] for key in ("feed_token", "scanner_token", "ops_token")] + [team["token"] for team in config["teams"]],
            "history": [], "history_floor": 0,
            **{name: {} for name in COLLECTIONS}}

def _bad(message="Invalid state document"): invalid(message)

def _history_foundation(value, force=False):
    """Give a document without reconstructible history the history
    foundation: a Stage 1/2 export or a pre-foundation state file has no
    recorded requests, so the imported document itself becomes the earliest
    reconstructible day, which is also the criterion-21 lower bound for
    ``as_of``.  On import (force) the snapshot is taken even at day 0 so the
    bound stays answerable; on restart an untouched day-0 store stays
    identical.
    """
    if type(value) is not dict: return value
    value=copy.deepcopy(value)
    if type(value.get("history")) is not list: value["history"]=[]
    floor=value.get("history_floor")
    if type(floor) is not int or floor<0: value["history_floor"]=0
    day=value.get("day")
    if type(day) is int and day>=0 and not value["history"] and (force or day>0):
        if day>value["history_floor"]: value["history_floor"]=day
        value["history"]=[{"day":day,"state":{k:copy.deepcopy(v) for k,v in value.items() if k not in ("history","history_floor")}}]
    return value

def migrate_stage1(value):
    """Copy a genuine Stage 1 export and add the Stage 2 plain ecosystem."""
    if not isinstance(value, dict): return value
    releases=value.get("releases", {})
    advisories=value.get("advisories", {})
    scans=value.get("scans", {})
    records=list(releases.values())+list(advisories.values())
    records += [p for s in scans.values() if isinstance(s,dict) for p in s.get("packages",[])]
    # Do not touch Stage 2 documents: in particular, replay records must be
    # retained byte-for-byte (and not receive normalized request fields).
    if any(isinstance(r,dict) and "ecosystem" in r for r in records): return value
    value=copy.deepcopy(value)
    for item in value.get("releases",{}).values():
        if isinstance(item,dict):
            item["ecosystem"]="plain"
            item.setdefault("yanked", False)
    for item in value.get("advisories",{}).values():
        if isinstance(item,dict): item["ecosystem"]="plain"
    for scan in value.get("scans",{}).values():
        if isinstance(scan,dict):
            for item in scan.get("packages",[]):
                if isinstance(item,dict): item["ecosystem"]="plain"
    return value

def _release_key(package_name, ver, eco):
    return package_name+"@"+ver if eco=="plain" else eco+"/"+package_name+"@"+ver

def validate_state(value):
    if type(value) is not dict or not {"format","config","day","token_history",*COLLECTIONS}<=set(value) or set(value)-{"format","config","day","token_history",*COLLECTIONS,"history","history_floor"}: _bad()
    if type(value["format"]) is not int or value["format"] != 1 or type(value["day"]) is not int or value["day"] < 0: _bad()
    config=value["config"]
    if config is not None: reset_config(config)
    if type(value["token_history"]) is not list or any(type(t) is not str or not t for t in value["token_history"]): _bad()
    for name in COLLECTIONS:
        if type(value[name]) is not dict: _bad()
    if config is None and value["token_history"]: _bad("Token history without configuration")
    deployments={} if config is None else {d["deployment_id"]:d for d in config["deployments"]}
    if config is not None:
        current=[config[k] for k in ("feed_token","scanner_token","ops_token")]+[t["token"] for t in config["teams"]]
        if not set(current)<=set(value["token_history"]): _bad("Missing current token history")

    releases=value["releases"]
    for key,item in releases.items():
        if type(key) is not str or type(item) is not dict or not {"package","version","day","ecosystem"}<=set(item) or set(item)-{"package","version","day","ecosystem","yanked","requires"}: _bad()
        if "yanked" in item and type(item["yanked"]) is not bool: _bad()
        package(item["package"]); ecosystem(item["ecosystem"]); version(item["version"],item["ecosystem"]); integer(item["day"])
        item.setdefault("requires", [])
        if type(item["requires"]) is not list or len(item["requires"])>10: _bad()
        names=set()
        for req in item["requires"]:
            if type(req) is not dict or set(req)!={"package","range"}: _bad()
            package(req["package"])
            if req["package"]==item["package"] or req["package"] in names: _bad()
            names.add(req["package"]); version_range(req["range"],item["ecosystem"])
        if key!=_release_key(item["package"],item["version"],item["ecosystem"]) or item["day"]>value["day"]: _bad()

    for key,item in value["advisories"].items():
        if type(key) is not str or type(item) is not dict or set(item)!={"advisory_id","package","ranges","severity","likelihood","published_day","exploited_day","ecosystem"}: _bad()
        if key!=item["advisory_id"]: _bad()
        identifier(key); package(item["package"]); ecosystem(item["ecosystem"])
        if type(item["ranges"]) is not list or not item["ranges"]: _bad()
        for r in item["ranges"]: version_range(r,item["ecosystem"])
        integer(item["severity"],0,100); integer(item["likelihood"],0,1000); integer(item["published_day"])
        if item["published_day"]>value["day"]: _bad()
        if item["exploited_day"] is not None:
            integer(item["exploited_day"])
            if item["exploited_day"]<item["published_day"] or item["exploited_day"]>value["day"]: _bad()

    for did,scan in value["scans"].items():
        if did not in deployments or type(scan) is not dict or set(scan)!={"packages","last_scan_day"}: _bad()
        if type(scan["packages"]) is not list or len({(p.get("ecosystem"),p.get("package")) for p in scan["packages"]})!=len(scan["packages"]): _bad()
        for p in scan["packages"]:
            if type(p) is not dict or set(p)!={"package","version","ecosystem"}: _bad()
            package(p["package"]); ecosystem(p["ecosystem"]); version(p["version"],p["ecosystem"])
            if _release_key(p["package"],p["version"],p["ecosystem"]) not in releases: _bad("Unknown scan release")
        if scan["last_scan_day"] is not None:
            integer(scan["last_scan_day"])
            if scan["last_scan_day"]>value["day"]: _bad()

    for key,life in value["exposures"].items():
        if type(life) is not dict or set(life)!={"deployment_id","advisory_id","opened_day","fix_by"}: _bad()
        if key!=life["deployment_id"]+"/"+life["advisory_id"] or life["deployment_id"] not in deployments or life["advisory_id"] not in value["advisories"] or life["deployment_id"] not in value["scans"]: _bad()
        integer(life["opened_day"]); integer(life["fix_by"])
        if life["opened_day"]>value["day"]: _bad()

    for day,plan in value["plans"].items():
        if type(day) is not str or not day.isdigit() or type(plan) is not dict or set(plan)!={"day","slots","upgrades"}: _bad()
        integer(plan["day"]); integer(plan["slots"]);
        if str(plan["day"])!=day or plan["day"]>value["day"] or type(plan["upgrades"]) is not list: _bad()
        for upgrade in plan["upgrades"]:
            if type(upgrade) is not dict or set(upgrade)!={"deployment_id","package","version","ecosystem"}: _bad()
            if upgrade["deployment_id"] not in deployments: _bad()
            package(upgrade["package"]); ecosystem(upgrade["ecosystem"]); version(upgrade["version"],upgrade["ecosystem"])
            if _release_key(upgrade["package"],upgrade["version"],upgrade["ecosystem"]) not in releases: _bad()

    for did,freezes in value["freezes"].items():
        if did not in deployments or type(freezes) is not list: _bad()
        for freeze in freezes:
            if type(freeze) is not dict or set(freeze)!={"deployment_id","from","until","day"} or freeze["deployment_id"]!=did: _bad()
            integer(freeze["from"]); integer(freeze["until"]); integer(freeze["day"])
            if freeze["from"]<freeze["day"] or freeze["until"]<freeze["from"] or freeze["day"]>value["day"]: _bad()
    for did,changes in value["changes"].items():
        if did not in deployments or type(changes) is not list: _bad()
        for change in changes:
            if type(change) is not dict or "day" not in change or set(change)-{"day","criticality","windows"}: _bad()
            integer(change["day"])
            if change["day"]>value["day"] or not ({"criticality","windows"}&set(change)): _bad()
            if "criticality" in change: integer(change["criticality"],1,5)
            if "windows" in change:
                if type(change["windows"]) is not list or not change["windows"] or any(type(x) is not int or x<0 or x>6 for x in change["windows"]): _bad()
                if len(set(change["windows"]))!=len(change["windows"]): _bad()

    for key,record in value["idempotency"].items():
        if type(key) is not str or type(record) is not dict or set(record)!={"request","response"}: _bad()
        request,response=record["request"],record["response"]
        if type(request) is not dict or set(request)!={"path","body"} or type(request["path"]) is not str or not request["path"] or type(request["body"]) is not dict: _bad()
        if type(response) is not dict or set(response)!={"status","body"} or type(response["body"]) is not str or type(response["status"]) is not int: _bad()
    history=value.get("history",[]); floor=value.get("history_floor",0)
    if type(history) is not list: _bad()
    integer(floor)
    if floor>value["day"]: _bad()
    for entry in history:
        if type(entry) is not dict or set(entry)!={"day","state"}: _bad()
        integer(entry["day"])
        if entry["day"]>value["day"]: _bad()
        snap=entry["state"]
        if type(snap) is not dict or "history" in snap or "history_floor" in snap: _bad()
        validate_state(snap)
        if snap["day"]!=entry["day"] or entry["day"]<floor: _bad()
    return value

class Store:
    def __init__(self,path):
        self.path=Path(path).absolute(); self.lock=threading.RLock(); self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            self.state=json.loads(self.path.read_text(encoding="utf-8"))
            if self.state["format"]!=1: raise ValueError("Unsupported state format")
            if self.state["config"] is not None: reset_config(self.state["config"])
            self.state=_history_foundation(self.state)
        else: self.state=initial_state()
    def replace(self,state):
        with self.lock:
            data=json.dumps(state,ensure_ascii=True,separators=(",",":")).encode(); fd,tmp=tempfile.mkstemp(prefix=self.path.name+".",dir=self.path.parent)
            try:
                with os.fdopen(fd,"wb") as stream: stream.write(data); stream.flush(); os.fsync(stream.fileno())
                os.replace(tmp,self.path); self.state=state
                directory=os.open(self.path.parent,os.O_RDONLY|os.O_DIRECTORY)
                try: os.fsync(directory)
                finally: os.close(directory)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
    def reset(self,config): reset_config(config); self.replace(initial_state(config))
    def export(self):
        with self.lock: return copy.deepcopy(self.state)
    def import_state(self,candidate):
        candidate=migrate_stage1(candidate)
        candidate=_history_foundation(candidate,True)
        try: validate_state(candidate)
        except APIError: raise
        except (KeyError,TypeError,ValueError,AttributeError,IndexError,RecursionError): invalid("Invalid state document")
        self.replace(copy.deepcopy(candidate))
