"""Locked state with durable atomic replacement before publication."""
import copy, json, os, tempfile, threading
from pathlib import Path
from .validation import APIError, reset_config, invalid, identifier, package, version, integer, version_range

COLLECTIONS = ("releases", "advisories", "scans", "plans", "idempotency", "exposures", "changes")

def initial_state(config=None):
    return {"format": 1, "config": config, "day": 0,
            "token_history": [] if config is None else
                [config[key] for key in ("feed_token", "scanner_token", "ops_token")] +
                [team["token"] for team in config["teams"]],
            **{name: {} for name in COLLECTIONS}}

def _bad(message="Invalid state document"):
    invalid(message)

def validate_state(value):
    """Validate an exported state without changing the live store."""
    if type(value) is not dict or set(value) != {"format", "config", "day", "token_history", *COLLECTIONS}:
        _bad()
    if type(value["format"]) is not int or value["format"] != 1 or type(value["day"]) is not int or value["day"] < 0:
        _bad()
    config = value["config"]
    if config is not None:
        reset_config(config)
    if type(value["token_history"]) is not list or any(type(t) is not str or not t for t in value["token_history"]): _bad()
    for name in COLLECTIONS:
        if type(value[name]) is not dict: _bad()
    if config is None and value["token_history"]: _bad("Token history without configuration")
    if config is not None:
        current = [config[k] for k in ("feed_token", "scanner_token", "ops_token")] + [t["token"] for t in config["teams"]]
        if not set(current) <= set(value["token_history"]): _bad("Missing current token history")
    deployments = {} if config is None else {d["deployment_id"]: d for d in config["deployments"]}
    advisories, releases = value["advisories"], value["releases"]
    for key, item in releases.items():
        if type(key) is not str: _bad()
        if type(item) is not dict or set(item) != {"package", "version", "day"}: _bad()
        package(item["package"]); version(item["version"]); integer(item["day"])
        if key != item["package"] + "@" + item["version"] or item["day"] > value["day"]: _bad()
    for key, item in advisories.items():
        if type(key) is not str or type(item) is not dict or set(item) != {"advisory_id","package","ranges","severity","likelihood","published_day","exploited_day"}: _bad()
        if key != item["advisory_id"]: _bad()
        identifier(key); package(item["package"])
        if type(item["ranges"]) is not list or not item["ranges"]: _bad()
        for r in item["ranges"]: version_range(r)
        integer(item["severity"], 0, 100); integer(item["likelihood"], 0, 1000); integer(item["published_day"])
        if item["exploited_day"] is not None: integer(item["exploited_day"])
    for did, scan in value["scans"].items():
        if did not in deployments or type(scan) is not dict or set(scan) != {"packages","last_scan_day"}: _bad()
        if type(scan["packages"]) is not list or len({p.get("package") for p in scan["packages"]}) != len(scan["packages"]): _bad()
        for p in scan["packages"]:
            if type(p) is not dict or set(p) != {"package","version"}: _bad()
            package(p["package"]); version(p["version"])
            if p["package"]+"@"+p["version"] not in releases: _bad("Unknown scan release")
        if scan["last_scan_day"] is not None: integer(scan["last_scan_day"])
    for key, life in value["exposures"].items():
        if type(life) is not dict or set(life) != {"deployment_id","advisory_id","opened_day","fix_by"}: _bad()
        if key != life["deployment_id"] + "/" + life["advisory_id"] or life["deployment_id"] not in deployments or life["advisory_id"] not in advisories: _bad()
        if life["deployment_id"] not in value["scans"]: _bad()
        integer(life["opened_day"]); integer(life["fix_by"])
    for day, plan in value["plans"].items():
        if type(day) is not str or not day.isdigit() or type(plan) is not dict or set(plan) != {"day","slots","upgrades"}: _bad()
        integer(plan["day"]); integer(plan["slots"]); 
        if str(plan["day"]) != day or type(plan["upgrades"]) is not list: _bad()
    for did, changes in value["changes"].items():
        if did not in deployments or type(changes) is not list: _bad()
    for key, record in value["idempotency"].items():
        if type(key) is not str or type(record) is not dict or set(record) != {"request","response"}: _bad()
        if type(record["request"]) is not dict or set(record["request"]) != {"path","body"}: _bad()
        if type(record["response"]) is not dict or set(record["response"]) != {"status","body"}: _bad()
        if type(record["response"]["body"]) is not str or type(record["response"]["status"]) is not int: _bad()
    return value

class Store:
    def __init__(self,path):
        self.path=Path(path).absolute(); self.lock=threading.RLock(); self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            self.state=json.loads(self.path.read_text(encoding="utf-8"))
            if self.state["format"]!=1: raise ValueError("Unsupported state format")
            if self.state["config"] is not None: reset_config(self.state["config"])
        else:self.state=initial_state()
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
        # Validation must turn every malformed document into the API's 422,
        # rather than allowing a KeyError/TypeError to escape as a server 500.
        try:
            validate_state(candidate)
        except APIError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError):
            invalid("Invalid state document")
        # replace() is the only publication point; failed validation cannot
        # mutate the live state or its on-disk representation.
        self.replace(copy.deepcopy(candidate))
