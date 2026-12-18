"""Locked state with durable atomic replacement before publication."""
import copy, json, os, tempfile, threading
from pathlib import Path
from .validation import (array, ecosystem, identifier, integer, invalid, object_fields,
                         package, parse_json, reset_config, same_version, string, version, version_range,
                         windows)

LEGACY_FORMAT = 1
MOMENT_FORMAT = 2
COLLECTIONS = ("releases", "advisories", "scans", "plans", "idempotency", "exposures", "changes", "freezes")
IMAGE_FIELDS = ("config", "day", "token_history", *COLLECTIONS)
HISTORY_FIELDS = {"history", "history_floor"}
MOMENT_FIELDS = {"baseline", "moments", "scan_floor", "known_floor"}

# Timed mutation inputs as stored by the HTTP handlers, after normalization.
# Each entry describes allowed callers and required/optional fields besides day.
_MOMENT_ROUTES = {
    "/releases": (("feed",), ("package", "version", "ecosystem", "requires"), ()),
    "/yanks": (("feed",), ("package", "version", "ecosystem"), ()),
    "/advisories": (("feed",), ("advisory_id", "package", "ranges", "severity", "likelihood"), ("ecosystem",)),
    "/advisories/*/amendments": (("feed",), (), ("ranges", "severity")),
    "/advisories/*/withdrawal": (("feed",), (), ()),
    "/advisories/*/exploited": (("feed",), (), ("since",)),
    "/deployments/*/scans": (("scanner",), ("packages",), ()),
    "/deployments/*/changes": (("ops",), (), ("criticality", "windows")),
    "/tokens": (("ops",), ("token",), ("role", "team_id")),
    "/freezes": (("team", "ops"), ("deployment_id", "from", "until"), ()),
    "/acceptances": (("team", "ops"), ("deployment_id", "advisory_id", "until"), ()),
    "/plans": (("ops",), ("slots",), ()),
}


def state_snapshot(value):
    """Detach the state image shared by inherited snapshots and the baseline."""
    image = {"format": LEGACY_FORMAT, **{key: copy.deepcopy(value[key]) for key in IMAGE_FIELDS}}
    # Keep pre-acceptance images in their original shape.
    if "acceptances" in value:
        image["acceptances"] = copy.deepcopy(value["acceptances"])
    return image


def _add_moment_foundation(value):
    day = value["day"]
    value.update(format=MOMENT_FORMAT, scan_floor=day, known_floor=day, moments=[],
                 baseline={"state": state_snapshot(value), "history_count": len(value["history"])})
    return value


def initial_state(config=None):
    return _add_moment_foundation({
        "config": config, "day": 0,
        "token_history": [] if config is None else
            [config[key] for key in ("feed_token", "scanner_token", "ops_token")] + [team["token"] for team in config["teams"]],
        "history": [], "history_floor": 0,
        **{name: {} for name in COLLECTIONS},
    })


def _bad(message="Invalid state document"):
    invalid(message)


def _legacy_history(value, *, importing):
    """Keep usable history or anchor it at the earliest reconstructible day."""
    has_foundation = HISTORY_FIELDS <= value.keys()
    history = value.setdefault("history", [])
    day = value["day"]
    integer(value.setdefault("history_floor", 0), 0, day)
    if type(history) is not list:
        _bad()
    if not history and (day > 0 or (importing and not has_foundation)):
        value["history_floor"] = day
        history.append({"day": day, "state": state_snapshot(value)})


def _migrate_stage1(value):
    """Add the Stage 2 plain ecosystem to Stage 1 domain records."""
    releases=value.get("releases", {})
    advisories=value.get("advisories", {})
    scans=value.get("scans", {})
    records=list(releases.values())+list(advisories.values())
    records += [p for s in scans.values() if isinstance(s,dict) for p in s.get("packages",[])]
    # Do not touch Stage 2 documents: in particular, replay records must be
    # retained byte-for-byte (and not receive normalized request fields).
    if any(isinstance(r,dict) and "ecosystem" in r for r in records): return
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


def _release_key(package_name, ver, eco):
    return package_name+"@"+ver if eco=="plain" else eco+"/"+package_name+"@"+ver

def _document_format(value, *, snapshot=False):
    if type(value) is not dict:
        _bad()
    format_number = value.get("format")
    if type(format_number) is not int or format_number not in (LEGACY_FORMAT, MOMENT_FORMAT):
        _bad("Unsupported state format")
    required = {"format", *IMAGE_FIELDS}
    if format_number == LEGACY_FORMAT:
        allowed = required | HISTORY_FIELDS
    else:
        required |= HISTORY_FIELDS | MOMENT_FIELDS
        allowed = required
    if snapshot or format_number == MOMENT_FORMAT:
        allowed = allowed | {"acceptances"}
    if not required <= value.keys() <= allowed:
        _bad()
    return format_number


def _validate_requirements(requirements, name, eco):
    if len(array(requirements)) > 10:
        _bad("Too many release requirements")
    names = {name}
    for requirement in requirements:
        object_fields(requirement, ("package", "range"))
        dependency = package(requirement["package"])
        if dependency in names:
            _bad("Duplicate or self requirement")
        names.add(dependency)
        version_range(requirement["range"], eco)


def _validate_image(value):
    integer(value["day"])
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
        _validate_requirements(item.get("requires", []), item["package"], item["ecosystem"])
        if key!=_release_key(item["package"],item["version"],item["ecosystem"]) or item["day"]>value["day"]: _bad()

    for key,item in value["advisories"].items():
        required={"advisory_id","package","ranges","severity","likelihood","published_day","exploited_day","ecosystem"}
        if type(key) is not str or type(item) is not dict or not required<=set(item) or set(item)-required-{"amended_day","withdrawn_day"}: _bad()
        if key!=item["advisory_id"]: _bad()
        identifier(key); package(item["package"]); ecosystem(item["ecosystem"])
        if type(item["ranges"]) is not list or not item["ranges"]: _bad()
        for r in item["ranges"]: version_range(r,item["ecosystem"])
        integer(item["severity"],0,100); integer(item["likelihood"],0,1000); integer(item["published_day"])
        if item["published_day"]>value["day"]: _bad()
        if item["exploited_day"] is not None:
            integer(item["exploited_day"])
            if item["exploited_day"]<item["published_day"] or item["exploited_day"]>value["day"]: _bad()

        for field in ("amended_day","withdrawn_day"):
            if item.get(field) is not None:
                integer(item[field],item["published_day"],value["day"])

    for did,scan in value["scans"].items():
        if did not in deployments or type(scan) is not dict or set(scan)!={"packages","last_scan_day"}: _bad()
        if type(scan["packages"]) is not list or len({(p.get("ecosystem"),p.get("package")) for p in scan["packages"]})!=len(scan["packages"]): _bad()
        for p in scan["packages"]:
            if type(p) is not dict or set(p)!={"package","version","ecosystem"}: _bad()
            package(p["package"]); ecosystem(p["ecosystem"]); version(p["version"],p["ecosystem"])
            eco, name, ver = p["ecosystem"], p["package"], p["version"]
            # Scanners can use a spelling equivalent to the catalog version.
            if _release_key(name, ver, eco) not in releases and not any(
                    r["ecosystem"] == eco and r["package"] == name
                    and same_version(r["version"], ver, eco) for r in releases.values()):
                _bad("Unknown scan release")
        if scan["last_scan_day"] is not None:
            integer(scan["last_scan_day"])
            if scan["last_scan_day"]>value["day"]: _bad()

    for key,life in value["exposures"].items():
        if type(life) is not dict or set(life)!={"deployment_id","advisory_id","opened_day","fix_by"}: _bad()
        if key!=life["deployment_id"]+"/"+life["advisory_id"] or life["deployment_id"] not in deployments or life["advisory_id"] not in value["advisories"] or life["deployment_id"] not in value["scans"]: _bad()
        integer(life["opened_day"]); integer(life["fix_by"])
        if life["opened_day"]>value["day"]: _bad()

    # Intervals belong to existing pairs, whether or not they are still
    # exposed in this image (late scans can even revise their admission day).
    acceptances = value.get("acceptances", {})
    if type(acceptances) is not dict:
        _bad("Invalid acceptance collection")
    for pair, intervals in acceptances.items():
        if not array(intervals):
            _bad("Expected an acceptance interval")
        for interval in intervals:
            object_fields(interval, ("deployment_id", "advisory_id", "from", "until"))
            did = identifier(interval["deployment_id"])
            aid = identifier(interval["advisory_id"])
            if pair != f"{did}/{aid}" or did not in deployments or aid not in value["advisories"]:
                _bad("Invalid acceptance pair")
            start = integer(interval["from"], value["advisories"][aid]["published_day"], value["day"])
            integer(interval["until"], start)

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


def _validate_snapshot(snapshot):
    if _document_format(snapshot, snapshot=True) != LEGACY_FORMAT or snapshot.keys() & HISTORY_FIELDS:
        _bad("Invalid state image")
    _validate_image(snapshot)


def _validate_history(value):
    history = value.get("history", [])
    floor = integer(value.get("history_floor", 0), 0, value["day"])
    if type(history) is not list:
        _bad()
    for entry in history:
        if type(entry) is not dict or entry.keys() != {"day", "state"}:
            _bad()
        integer(entry["day"], floor, value["day"])
        _validate_snapshot(entry["state"])
        if entry["state"]["day"] != entry["day"]:
            _bad()


def _validate_moment_caller(key, roles, team_ids):
    try:
        decoded = json.loads(key)
    except (ValueError, RecursionError):
        _bad("Invalid moment replay key")
    if (type(decoded) is not list or len(decoded) != 2
            or type(decoded[0]) is not list or len(decoded[0]) != 2):
        _bad("Invalid moment replay key")
    (role, team_id), retry_key = decoded
    if role not in roles or type(retry_key) is not str or not 1 <= len(retry_key) <= 200:
        _bad("Invalid caller or idempotency key for moment")
    if role == "team":
        if identifier(team_id) not in team_ids:
            _bad("Unknown moment caller team")
    elif team_id is not None:
        _bad("Invalid moment caller identity")
    if key != json.dumps(decoded, separators=(",", ":")):
        _bad("Noncanonical moment replay key")
    return role, team_id


def _validate_moment_request(key, request, day, advisories, deployments, team_ids):
    """Validate a new moment's inputs without applying its effects or rewriting its response."""
    path, body = request["path"], request["body"]
    parts = path.split("/")
    target = None
    if len(parts) == 4 and not parts[0]:
        target = identifier(parts[2])
        path = f"/{parts[1]}/*/{parts[3]}"
    route = _MOMENT_ROUTES.get(path)
    if route is None:
        _bad("Unknown timed mutation path")
    roles, required, optional = route
    role, team_id = _validate_moment_caller(key, roles, team_ids)
    object_fields(body, ("day", *required), optional)
    integer(body["day"], day, day)

    if path in ("/releases", "/yanks"):
        name = package(body["package"])
        eco = ecosystem(body["ecosystem"])
        version(body["version"], eco)
        if path == "/releases":
            _validate_requirements(body["requires"], name, eco)
    elif path == "/advisories":
        identifier(body["advisory_id"])
        package(body["package"])
        eco = ecosystem(body.get("ecosystem", "plain"))
        if not array(body["ranges"]):
            _bad("At least one advisory range is required")
        for span in body["ranges"]:
            version_range(span, eco)
        integer(body["severity"], 0, 100)
        integer(body["likelihood"], 0, 1000)
    elif path.startswith("/advisories/"):
        if target not in advisories:
            _bad("Unknown advisory for moment")
        if path.endswith("/amendments"):
            if not {"ranges", "severity"} & body.keys():
                _bad("Expected an advisory amendment")
            if "ranges" in body:
                if not 1 <= len(array(body["ranges"])) <= 10:
                    _bad("Expected 1 to 10 ranges")
                for span in body["ranges"]:
                    version_range(span, advisories[target]["ecosystem"])
            if "severity" in body:
                integer(body["severity"], 0, 100)
        elif path.endswith("/exploited"):
            integer(body.get("since", day), 0, day)
    elif path.startswith("/deployments/"):
        if target not in deployments:
            _bad("Unknown deployment for moment")
        if path.endswith("/scans"):
            names = set()
            for item in array(body["packages"]):
                object_fields(item, ("package", "version", "ecosystem"))
                name, eco = package(item["package"]), ecosystem(item["ecosystem"])
                version(item["version"], eco)
                if (eco, name) in names:
                    _bad("Duplicate scan package")
                names.add((eco, name))
        else:
            if not {"criticality", "windows"} & body.keys():
                _bad("Expected a deployment change")
            if "criticality" in body:
                integer(body["criticality"], 1, 5)
            if "windows" in body:
                windows(body["windows"])
    elif path == "/tokens":
        string(body["token"])
        if ("role" in body) == ("team_id" in body):
            _bad("Expected exactly one token selector")
        if "team_id" in body:
            if identifier(body["team_id"]) not in team_ids:
                _bad("Unknown token team for moment")
        elif body["role"] not in ("feed", "scanner"):
            _bad("Invalid token role for moment")
    elif path == "/freezes":
        deployment = deployments.get(identifier(body["deployment_id"]))
        if deployment is None or (role == "team" and deployment["team_id"] != team_id):
            _bad("Unknown deployment for freeze moment")
        integer(body["until"], integer(body["from"], day))
    elif path == "/acceptances":
        deployment = deployments.get(identifier(body["deployment_id"]))
        if deployment is None or (role == "team" and deployment["team_id"] != team_id):
            _bad("Unknown deployment for acceptance moment")
        if identifier(body["advisory_id"]) not in advisories:
            _bad("Unknown advisory for acceptance moment")
        integer(body["until"], day)
    elif path == "/plans":
        integer(body["slots"], 0, 1000)


def _successful(record):
    return 200 <= record["response"]["status"] < 300


def _json_equal(actual, expected):
    """Compare decoded JSON without conflating booleans, integers and floats."""
    if type(actual) is not type(expected):
        return False
    if type(actual) is dict:
        return actual.keys() == expected.keys() and all(
            _json_equal(value, expected[key]) for key, value in actual.items())
    if type(actual) is list:
        return len(actual) == len(expected) and all(
            _json_equal(a, b) for a, b in zip(actual, expected))
    return actual == expected


def _validate_moment_snapshots(snapshots, moments, successes, inherited, acceptances):
    if len(snapshots) != len(moments):
        _bad("Snapshot history does not cover mutation moments")
    ordered_moments = sorted(moments, key=lambda m: (m["day"], m["position"]))
    # As with as_of reads, day takes precedence and history order breaks ties.
    ordered_snapshots = sorted(snapshots, key=lambda entry: entry["day"])
    expected = {}
    expected_acceptances = {}
    for entry, moment in zip(ordered_snapshots, ordered_moments):
        if entry["day"] != moment["day"]:
            _bad("Snapshot history does not cover mutation moments")
        key = moment["replay_key"]
        record = successes[key]
        expected[key] = record
        # Each snapshot contains the successful replay prefix on its timeline.
        # A future success must be absent even if marked as a refusal here.
        actual = {key: record for key, record in entry["state"]["idempotency"].items()
                  if key not in inherited and (key in successes or _successful(record))}
        if not _json_equal(actual, expected):
            _bad("Snapshot replay records do not match mutation moments")

        # Validate the interval prefix from successful inputs. Never
        # reevaluate admission against the rewritten scan/exposure history.
        request = record["request"]
        if request["path"] == "/acceptances":
            body = request["body"]
            did, aid = body["deployment_id"], body["advisory_id"]
            interval = {"deployment_id": did, "advisory_id": aid,
                        "from": moment["day"], "until": body["until"]}
            response = record["response"]
            if response["status"] != 201 or not _json_equal(
                    parse_json(response["body"].encode()), {"acceptance": interval}):
                _bad("Invalid acceptance replay response")
            expected_acceptances.setdefault(f"{did}/{aid}", []).append(interval)
        if entry["state"].get("acceptances", {}) != expected_acceptances:
            _bad("Snapshot acceptances do not match mutation moments")
    if acceptances != expected_acceptances:
        _bad("Current acceptances do not match mutation moments")


def _validate_moments(value):
    baseline = value["baseline"]
    if type(baseline) is not dict or baseline.keys() != {"state", "history_count"}:
        _bad("Invalid moment baseline")
    base_state = baseline["state"]
    _validate_snapshot(base_state)
    if base_state.get("acceptances"):
        _bad("Unexpected acceptances in the moment baseline")
    base_day = integer(base_state["day"], value["history_floor"], value["day"])
    for field in ("scan_floor", "known_floor"):
        integer(value[field], base_day, base_day)
    history = value["history"]
    count = integer(baseline["history_count"], 0, len(history))
    for position, entry in enumerate(history):
        if (position < count and entry["day"] > base_day
                or position >= count and entry["day"] < base_day):
            _bad("History does not match the moment baseline")
        if position < count and entry["state"].get("acceptances"):
            _bad("Unexpected acceptances in inherited history")

    records = value["idempotency"]
    inherited = base_state["idempotency"]
    if any(records.get(key) != record for key, record in inherited.items()):
        _bad("Baseline replay record changed")
    successes = {key: record for key, record in records.items()
                 if key not in inherited and _successful(record)}
    pending = set(successes)
    moments = value["moments"]
    if type(moments) is not list:
        _bad("Invalid moment list")
    config = value["config"]
    if moments and config is None:
        _bad("Mutation moments require configuration")
    deployments = {d["deployment_id"]: d for d in config["deployments"]} if config else {}
    team_ids = {t["team_id"] for t in config["teams"]} if config else set()
    highest_day = base_day
    for position, moment in enumerate(moments):
        if type(moment) is not dict or moment.keys() != {"day", "position", "replay_key"}:
            _bad("Invalid moment")
        day = integer(moment["day"], base_day, value["day"])
        integer(moment["position"], position, position)
        key = moment["replay_key"]
        if type(key) is not str or key not in pending:
            _bad("Invalid moment replay reference")
        pending.remove(key)
        request = records[key]["request"]
        _validate_moment_request(key, request, day, value["advisories"], deployments, team_ids)
        if request["path"] == "/acceptances" and day < highest_day:
            _bad("Backdated acceptance moment")
        highest_day = max(highest_day, day)
    if pending or highest_day != value["day"]:
        _bad("Incomplete moment history")
    _validate_moment_snapshots(history[count:], moments, successes, inherited, value.get("acceptances", {}))


def validate_state(value):
    format_number = _document_format(value)
    _validate_image(value)
    _validate_history(value)
    if format_number == MOMENT_FORMAT:
        _validate_moments(value)
    return value


def prepare_state(value, *, importing=False):
    """Validate an owned document, migrating pre-marker state in place."""
    if _document_format(value) == LEGACY_FORMAT:
        integer(value["day"])
        _migrate_stage1(value)
        for release in value["releases"].values():
            release.setdefault("requires", [])
        _legacy_history(value, importing=importing)
        _add_moment_foundation(value)
    return validate_state(value)


class Store:
    def __init__(self,path):
        self.path=Path(path).absolute(); self.lock=threading.RLock(); self.path.parent.mkdir(parents=True,exist_ok=True)
        if self.path.exists():
            self.state = prepare_state(json.loads(self.path.read_text(encoding="utf-8")))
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
    def import_state(self, candidate):
        try:
            candidate = prepare_state(copy.deepcopy(candidate), importing=True)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError):
            invalid("Invalid state document")
        self.replace(candidate)
