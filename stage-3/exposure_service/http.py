"""HTTP boundary and route permissions and stage-1 business handlers."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
from urllib.parse import parse_qs, urlsplit

from .auth import authenticate, authorize
from .validation import (APIError, identifier, integer, invalid, parse_json,
                         object_fields, package, version, version_range,
                         array, windows, string, ecosystem, same_version)
from .mutations import commit_mutation
from .exposures import reconcile
from .reads import deployment_object, list_exposures, summary, state_at
from .planning import select_upgrades
from .dashboard import page

ROUTES = (
    ("POST", r"/releases", ("feed",), None),
    ("POST", r"/yanks", ("feed",), None),
    ("POST", r"/advisories", ("feed",), None),
    ("POST", r"/advisories/([^/]+)/exploited", ("feed",), "advisories"),
    ("GET", r"/advisories/([^/]+)", ("ops",), "advisories"),
    ("POST", r"/deployments/([^/]+)/scans", ("scanner",), "deployments"),
    ("POST", r"/deployments/([^/]+)/changes", ("ops",), "deployments"),
    ("GET", r"/deployments/([^/]+)", ("team", "ops"), "deployments"),
    ("GET", r"/exposures", ("team", "ops"), None),
    ("GET", r"/summary", ("ops",), None),
    ("POST", r"/plans", ("ops",), None),
    ("POST", r"/freezes", ("team", "ops"), None),
    ("POST", r"/tokens", ("ops",), None),
)

def not_found(): raise APIError(404, "not_found", "Resource not found")

def check_path(state, caller, collection, resource_id):
    if collection == "deployments":
        deps = [] if state["config"] is None else state["config"]["deployments"]
        item = next((x for x in deps if x["deployment_id"] == resource_id), None)
        if item is None or (caller.role == "team" and caller.team_id != item["team_id"]): not_found()
    elif resource_id not in state[collection]: not_found()

def as_of_value(value,state):
    if re.fullmatch(r"[0-9]+",value) is None: invalid("Invalid as_of")
    digits=value.lstrip("0") or "0"
    if len(digits)>len(str(state["day"])): invalid("Invalid as_of")
    integer(int(digits),0,state["day"])

def exposure_query(query, state, caller):
    params = parse_qs(query, keep_blank_values=True)
    if params.keys()-{"deployment_id","limit","after","ecosystem","as_of"} or any(len(v)!=1 for v in params.values()): invalid("Unknown or repeated query parameter")
    if "ecosystem" in params: ecosystem(params["ecosystem"][0])
    if "deployment_id" in params: check_path(state, caller, "deployments", params["deployment_id"][0])
    if "limit" in params:
        value=params["limit"][0]
        if not re.fullmatch(r"[0-9]+", value) or len(value)>3: invalid("Invalid limit")
        integer(int(value),1,500)
    if "after" in params:
        parts=params["after"][0].split("/")
        if len(parts)!=2: invalid("Invalid cursor")
        for part in parts: identifier(part)
    if "as_of" in params: as_of_value(params["as_of"][0],state)
    return params

def idempotency_key(headers):
    values=headers.get_all("Idempotency-Key", [])
    if len(values)!=1: invalid("Expected one idempotency key")
    value=values[0]
    if not 1<=len(value)<=200: invalid("Invalid idempotency key")
    return value

def deployment(state, did): return next(d for d in state["config"]["deployments"] if d["deployment_id"]==did)

def validate_day(value): return integer(value)

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,store): self.store=store; super().__init__(address,Handler)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass
    def body(self):
        if self.headers.get("Transfer-Encoding") is not None: invalid("Transfer-Encoding is unsupported")
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1 or not re.fullmatch(r"[0-9]+",lengths[0]): invalid("Expected Content-Length")
        return parse_json(self.rfile.read(int(lengths[0])))
    def handle_request(self):
        try:
            with self.server.store.lock: status,payload=self.dispatch()
        except APIError as e: status=e.status; payload={"error":{"code":e.code,"message":e.message}}
        except OSError: status=500; payload={"error":{"code":"storage_error","message":"Storage operation failed"}}
        data=payload if isinstance(payload,bytes) else (b"" if payload is None else json.dumps(payload,separators=(",",":")).encode())
        self.send_response(status); self.send_header("Content-Type", "text/html; charset=utf-8" if self.command == "GET" and urlsplit(self.path).path == "/dashboard" else "application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers()
        if self.command!="HEAD": self.wfile.write(data)

    def dispatch(self):
        path=urlsplit(self.path)
        if self.command == "GET" and path.path == "/dashboard":
            return 200, page()
        if self.command=="GET" and path.path=="/health": return 200,{"status":"ok"}
        if self.command=="POST" and path.path=="/_test/reset":
            self.server.store.reset(self.body()); return 204,None
        if self.command=="GET" and path.path=="/_test/export":
            return 200, self.server.store.export()
        if self.command=="POST" and path.path=="/_test/import":
            candidate = self.body()
            self.server.store.import_state(candidate)
            return 204,None
        state=self.server.store.state; public=path.path=="/health" or path.path.startswith("/_test/")
        caller=None if public else authenticate(self.headers.get("Authorization"),state)
        for method,pattern,roles,collection in ROUTES:
            match=re.fullmatch(pattern,path.path)
            if self.command!=method or match is None: continue
            authorize(caller,roles)
            rid=match.group(1) if match.groups() else None
            if collection: check_path(state,caller,collection,rid)
            if path.path=="/exposures": return 200,list_exposures(state,caller,exposure_query(path.query,state,caller))
            if method=="GET":
                if path.path=="/summary":
                    summary_params=parse_qs(path.query,keep_blank_values=True)
                    if "as_of" in summary_params:
                        if len(summary_params["as_of"])!=1: invalid("Repeated as_of")
                        as_of_value(summary_params["as_of"][0],state)
                        state_at(state, int(summary_params["as_of"][0]))
                    return 200,summary(state, int(summary_params["as_of"][0]) if "as_of" in summary_params else None)
                if path.path.startswith("/advisories/"): return 200,{"advisory":state["advisories"][rid]}
                if path.path.startswith("/deployments/"):
                    params=parse_qs(path.query,keep_blank_values=True)
                    if params.keys()-{"as_of"} or any(len(v)!=1 for v in params.values()): invalid("Unknown or repeated query parameter")
                    view=state
                    if "as_of" in params:
                        as_of_value(params["as_of"][0],state)
                        as_of=int(params["as_of"][0])
                        view=state_at(state,as_of)
                    if view["config"] is None or not any(d["deployment_id"]==rid for d in view["config"]["deployments"]): not_found()
                    return 200,{"deployment":deployment_object(view,rid)}
                return 200,{"deployment":deployment_object(state,rid)}
            key=idempotency_key(self.headers); body=self.body()
            if path.path=="/releases": return self.release(state,caller,key,body)
            if path.path=="/yanks": return self.yank(state,caller,key,body)
            if path.path=="/advisories": return self.advisory(state,caller,key,body)
            if path.path.endswith("/exploited"): return self.exploited(state,caller,key,rid,body)
            if path.path.endswith("/scans"): return self.scan(state,caller,key,rid,body)
            if path.path.endswith("/changes"): return self.change(state,caller,key,rid,body)
            if path.path=="/tokens": return self.token(state,caller,key,body)
            if path.path=="/plans": return self.plan(state,caller,key,body)
            if path.path=="/freezes": return self.freeze(state,caller,key,body)
        not_found()

    def release(self,s,c,k,b):
        object_fields(b,("package","version","day"),("ecosystem","requires")); package(b["package"]); eco=b.get("ecosystem","plain"); ecosystem(eco); version(b["version"],eco); day=integer(b["day"])
        b=dict(b); b["ecosystem"]=eco
        requirements=b.get("requires",[])
        array(requirements)
        if len(requirements)>10: invalid("Too many requirements")
        required_names=set()
        for req in requirements:
            object_fields(req,("package","range")); name=package(req["package"])
            if name==b["package"] or name in required_names: invalid("Duplicate or self requirement")
            required_names.add(name); version_range(req["range"],eco)
        b["requires"]=requirements
        key=b["package"]+"@"+b["version"] if eco=="plain" else eco+"/"+b["package"]+"@"+b["version"]
        def act():
            # A release identity is ecosystem/package plus the ecosystem's
            # version equivalence class, not the request spelling.  Keep the
            # first request's spelling in storage and in its response.
            if any(r["package"] == b["package"] and
                   r.get("ecosystem", "plain") == eco and
                   same_version(r["version"], b["version"], eco)
                   for r in s["releases"].values()):
                raise APIError(409,"already_released","Release already exists")
            stored=dict(b)
            # Keep the release response backward-compatible while recording
            # mutable yank state in the durable release record.
            stored["yanked"] = False
            s["releases"][key]=stored
            return 201,{"release":{**b,"requires":b.get("requires",[])}}
        return commit_mutation(self.server.store,s,c,k,"/releases",b,day,act)
    def yank(self,s,c,k,b):
        object_fields(b,("package","version","day"),("ecosystem",))
        package(b["package"])
        eco=b.get("ecosystem","plain")
        ecosystem(eco)
        version(b["version"],eco)
        day=integer(b["day"])
        normalized=dict(b); normalized["ecosystem"]=eco
        def act():
            match=next((r for r in s["releases"].values()
                        if r["package"]==b["package"]
                        and r.get("ecosystem","plain")==eco
                        and same_version(r["version"],b["version"],eco)), None)
            if match is None:
                raise APIError(409,"unknown_release","Unknown release")
            if match.get("yanked",False):
                raise APIError(409,"already_yanked","Release already yanked")
            match["yanked"]=True
            return 200,{"yank":{"ecosystem":eco,"package":match["package"],
                                  "version":match["version"],"day":day}}
        return commit_mutation(self.server.store,s,c,k,"/yanks",normalized,day,act)
    def advisory(self,s,c,k,b):
        object_fields(b,("advisory_id","package","ranges","severity","likelihood","day"),("ecosystem",)); identifier(b["advisory_id"]); package(b["package"]); eco=b.get("ecosystem","plain"); ecosystem(eco); array(b["ranges"])
        if not b["ranges"]: invalid("At least one range is required")
        for r in b["ranges"]: version_range(r,eco)
        integer(b["severity"],0,100); integer(b["likelihood"],0,1000); day=integer(b["day"])
        aid=b["advisory_id"]
        def act():
            if aid in s["advisories"]: raise APIError(409,"already_exists","Advisory already exists")
            item={k:b[k] for k in b if k!="day"}; item["ecosystem"]=eco; item.update(published_day=day,exploited_day=None); s["advisories"][aid]=item; reconcile(s,day,advisory_id=aid); return 201,{"advisory":item}
        return commit_mutation(self.server.store,s,c,k,"/advisories",b,day,act)
    def exploited(self,s,c,k,aid,b):
        object_fields(b,("day",)); day=integer(b["day"])
        def act():
            item=s["advisories"][aid]
            if item["exploited_day"] is not None: raise APIError(409,"already_exploited","Advisory already exploited")
            item["exploited_day"]=day; return 200,{"advisory":item}
        return commit_mutation(self.server.store,s,c,k,"/advisories/"+aid+"/exploited",b,day,act)
    def scan(self,s,c,k,did,b):
        object_fields(b,("day","packages")); day=integer(b["day"]); array(b["packages"]); seen=set()
        for p in b["packages"]:
            object_fields(p,("package","version"),("ecosystem",)); package(p["package"]); eco=p.get("ecosystem","plain"); ecosystem(eco); version(p["version"],eco)
            p["ecosystem"]=eco
            if (eco,p["package"]) in seen: invalid("Duplicate package")
            seen.add((eco,p["package"]))
        def act():
            # Required state follows replay and stale_time; refusals are durable.
            for p in b["packages"]:
                if not any(r["package"]==p["package"] and r.get("ecosystem","plain")==p["ecosystem"] and same_version(r["version"],p["version"],p["ecosystem"]) for r in s["releases"].values()): raise APIError(409,"unknown_release","Unknown release")
            s["scans"][did]={"packages":b["packages"],"last_scan_day":day}; reconcile(s,day,deployment_id=did); return 200,{"deployment":deployment_object(s,did)}
        return commit_mutation(self.server.store,s,c,k,"/deployments/"+did+"/scans",b,day,act)
    def change(self,s,c,k,did,b):
        object_fields(b,("day",),("criticality","windows")); day=integer(b["day"])
        if not ({"criticality","windows"} & b.keys()): invalid("Expected a deployment change")
        if "criticality" in b: integer(b["criticality"],1,5)
        if "windows" in b: windows(b["windows"])
        def act():
            item=deployment(s,did); updated=dict(item); updated.update({x:b[x] for x in ("criticality","windows") if x in b}); s["config"]["deployments"][s["config"]["deployments"].index(item)]=updated; s["changes"].setdefault(did,[]).append(b); return 200,{"deployment":deployment_object(s,did)}
        return commit_mutation(self.server.store,s,c,k,"/deployments/"+did+"/changes",b,day,act)
    def token(self,s,c,k,b):
        object_fields(b,("day","token"),("role","team_id")); day=integer(b["day"]); string(b["token"])
        if ("role" in b)==("team_id" in b): invalid("Expected exactly one token selector")
        if "team_id" in b:
            identifier(b["team_id"]); role="team"
        else:
            role=b["role"]
            if role not in ("feed","scanner"): invalid("Invalid role")
        def act():
            if role=="team" and b["team_id"] not in [t["team_id"] for t in s["config"]["teams"]]: not_found()
            tokens=[s["config"][x+"_token"] for x in ("feed","scanner","ops")]+[t["token"] for t in s["config"]["teams"]]
            if b["token"] in tokens or b["token"] in s["token_history"]: raise APIError(409,"token_taken","Token already in use")
            if role=="team": next(t for t in s["config"]["teams"] if t["team_id"]==b["team_id"])["token"]=b["token"]
            else: s["config"][role+"_token"]=b["token"]
            s["token_history"].append(b["token"])
            return 200,{"token":({"team_id":b["team_id"],"day":day} if role=="team" else {"role":role,"day":day})}
        return commit_mutation(self.server.store,s,c,k,"/tokens",b,day,act)
    def freeze(self,s,c,k,b):
        object_fields(b,("deployment_id","from","until","day"))
        did=identifier(b["deployment_id"])
        start=integer(b["from"]); end=integer(b["until"]); day=integer(b["day"])
        if start < day or end < start: invalid("Invalid freeze interval")
        def act():
            item=next((d for d in s["config"]["deployments"] if d["deployment_id"]==did),None)
            if item is None or (c.role=="team" and item["team_id"]!=c.team_id): not_found()
            record={"deployment_id":did,"from":start,"until":end,"day":day}
            s["freezes"].setdefault(did,[]).append(record)
            return 201,{"freeze":record}
        return commit_mutation(self.server.store,s,c,k,"/freezes",b,day,act)

    def plan(self,s,c,k,b):
        object_fields(b,("day","slots")); day=integer(b["day"]); slots=integer(b["slots"],0,1000)
        def act():
            if str(day) in s["plans"]: raise APIError(409,"already_planned","Plan already exists")
            item={"day":day,"slots":slots,"upgrades":select_upgrades(s,day,slots)}; s["plans"][str(day)]=item; return 201,{"plan":item}
        return commit_mutation(self.server.store,s,c,k,"/plans",b,day,act)
    def __getattr__(self,name):
        if name.startswith("do_"): return self.handle_request
        raise AttributeError(name)
