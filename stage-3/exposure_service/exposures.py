from .validation import version, compare_versions, same_version

def affected(advisory,installed):
    eco=advisory.get("ecosystem","plain"); value=version(installed,eco)
    return any((r["introduced"] is None or compare_versions(value,version(r["introduced"],eco),eco)>=0) and (r["fixed"] is None or compare_versions(value,version(r["fixed"],eco),eco)<0) for r in advisory["ranges"])
def deadline(opened_day,severity): return opened_day+(7 if severity>=90 else 30 if severity>=70 else 90 if severity>=40 else 180)
def release_for(state, ecosystem, package, installed):
    return next((r for r in state["releases"].values() if r.get("ecosystem","plain")==ecosystem and r["package"]==package and same_version(r["version"],installed,ecosystem)),None)
def requirement_holds(requirement, installed, eco):
    low=requirement["range"]["introduced"]; high=requirement["range"]["fixed"]
    return (low is None or compare_versions(version(installed,eco),version(low,eco),eco)>=0) and (high is None or compare_versions(version(installed,eco),version(high,eco),eco)<0)
def via_for(state,did,target_eco,target_package):
    packages={(p.get("ecosystem","plain"),p["package"]):p["version"] for p in state["scans"].get(did,{}).get("packages",[])}
    graph={key:set() for key in packages}
    for key,ver in packages.items():
        release=release_for(state,key[0],key[1],ver)
        if release is None: continue
        for req in release.get("requires",[]):
            dest=(key[0],req["package"])
            if dest in packages: graph[key].add(dest)
    incoming={dest for edges in graph.values() for dest in edges}; roots=set(packages)-incoming
    target=(target_eco,target_package); result=set()
    for root in roots:
        todo=[root]; visited=set()
        while todo:
            node=todo.pop()
            if node in visited: continue
            visited.add(node)
            if node==target: result.add(root[1]); break
            todo.extend(graph.get(node,()))
    return sorted(result)
def reconcile(state,day,deployment_id=None,advisory_id=None):
    deployments=[deployment_id] if deployment_id is not None else state["scans"]
    advisories=[state["advisories"][advisory_id]] if advisory_id is not None else state["advisories"].values()
    for did in deployments:
        packages={(p.get("ecosystem","plain"),p["package"]):p["version"] for p in state["scans"].get(did,{}).get("packages",[])}
        for a in advisories:
            key=did+"/"+a["advisory_id"]; installed=packages.get((a.get("ecosystem","plain"),a["package"]))
            if installed is not None and affected(a,installed):
                if key not in state["exposures"]: state["exposures"][key]={"deployment_id":did,"advisory_id":a["advisory_id"],"opened_day":day,"fix_by":deadline(day,a["severity"])}
            else: state["exposures"].pop(key,None)
def exposure_object(state,lifetime,evaluation_day=None):
    """Serialize an exposure, evaluating time-dependent flags at the query day."""
    if evaluation_day is None: evaluation_day=state["day"]
    a=state["advisories"][lifetime["advisory_id"]]; eco=a.get("ecosystem","plain")
    installed=next(p["version"] for p in state["scans"][lifetime["deployment_id"]]["packages"] if p["package"]==a["package"] and p.get("ecosystem","plain")==eco)
    return {**lifetime,"ecosystem":eco,"package":a["package"],"version":installed,"via":via_for(state,lifetime["deployment_id"],eco,a["package"]),"exploited":a["exploited_day"] is not None and a["exploited_day"]<=evaluation_day,"overdue":evaluation_day>lifetime["fix_by"]}
def weight(a,lifetime,criticality,day): return criticality*a["severity"]*(10 if a["exploited_day"] is not None and a["exploited_day"]<=day else 1)*(5 if day>lifetime["fix_by"] else 1)
