from .validation import version, compare_versions

def affected(advisory,installed):
    eco=advisory.get("ecosystem","plain"); value=version(installed,eco)
    return any((r["introduced"] is None or compare_versions(value,version(r["introduced"],eco),eco)>=0) and (r["fixed"] is None or compare_versions(value,version(r["fixed"],eco),eco)<0) for r in advisory["ranges"])
def deadline(opened_day,severity): return opened_day+(7 if severity>=90 else 30 if severity>=70 else 90 if severity>=40 else 180)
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
def exposure_object(state,lifetime):
    a=state["advisories"][lifetime["advisory_id"]]; eco=a.get("ecosystem","plain")
    installed=next(p["version"] for p in state["scans"][lifetime["deployment_id"]]["packages"] if p["package"]==a["package"] and p.get("ecosystem","plain")==eco)
    return {**lifetime,"ecosystem":eco,"package":a["package"],"version":installed,"exploited":a["exploited_day"] is not None and a["exploited_day"]<=state["day"],"overdue":state["day"]>lifetime["fix_by"]}
def weight(a,lifetime,criticality,day): return criticality*a["severity"]*(10 if a["exploited_day"] is not None and a["exploited_day"]<=day else 1)*(5 if day>lifetime["fix_by"] else 1)
