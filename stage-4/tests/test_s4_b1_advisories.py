"""Stage 4B1 advisory shape, effective exploit day and replay compatibility."""
import copy
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest

from exposure_service.store import Store
from tests import test_s1b_mutations as mutations
from tests.test_foundation import config


class AdvisoryTests(unittest.TestCase):
    setUp = mutations.MutationTests.setUp
    tearDown = mutations.MutationTests.tearDown
    req = mutations.MutationTests.req

    def publish(self, aid="ADV", day=3, **extra):
        body={"advisory_id":aid,"package":"pkg","ranges":[{"introduced":None,"fixed":"2.0.0"}],
              "severity":90,"likelihood":100,"day":day,**extra}
        result=self.req("POST","/advisories",body,"feed")
        self.assertEqual(result[0],201)
        return body,result[1]["advisory"]

    def flag(self, body, aid="ADV", key="k", raw=False, token="feed"):
        return self.req("POST","/advisories/"+aid+"/exploited",body,token,key,raw)

    def error(self, result, status, code):
        self.assertEqual(result[0],status)
        self.assertEqual(result[1]["error"]["code"],code)

    def seed_exposure(self):
        self.assertEqual(self.req("POST","/releases",{"package":"pkg","version":"1.0.0","day":1},"feed")[0],201)
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":2,"packages":[{"package":"pkg","version":"1.0.0"}]},"scanner")[0],200)
        self.publish()
        self.assertIn("dep/ADV",self.store.state["exposures"])

    def business_state(self):
        return {k:copy.deepcopy(v) for k,v in self.store.state.items() if k!="idempotency"}

    def test_fresh_record_shape_and_omitted_since(self):
        body,item=self.publish()
        expected={k:v for k,v in body.items() if k!="day"}
        expected.update(ecosystem="plain",published_day=3,exploited_day=None,amended_day=None,withdrawn_day=None)
        self.assertEqual(item,expected)
        self.assertEqual(self.req("GET","/advisories/ADV",token="ops"),(200,{"advisory":expected}))
        expected["exploited_day"]=5
        self.assertEqual(self.flag({"day":5}),(200,{"advisory":expected}))
        self.assertEqual(self.req("GET","/advisories/ADV",token="ops"),(200,{"advisory":expected}))

    def test_since_inclusive_boundaries_and_zero(self):
        for aid,published,day,since in (("zero",0,0,0),("lower",3,8,3),("middle",8,10,9),("upper",10,12,12)):
            with self.subTest(aid=aid):
                self.publish(aid,published)
                status,result=self.flag({"day":day,"since":since},aid)
                self.assertEqual(status,200)
                self.assertEqual(result["advisory"]["exploited_day"],since)
                self.assertIsNone(result["advisory"]["amended_day"])
                self.assertIsNone(result["advisory"]["withdrawn_day"])
                self.assertEqual(self.store.state["day"],day)

    def test_invalid_bodies_are_atomic_and_do_not_reserve_key(self):
        self.seed_exposure()
        before=copy.deepcopy(self.store.state); disk=self.store.path.read_bytes()
        invalid=[{}, {"since":3}, {"day":5,"extra":1}]
        invalid += [{"day":5,"since":v} for v in (None,True,False,1.0,"3",[],{},-1,6)]
        invalid += [{"day":v,"since":0} for v in (None,True,1.0,"5",-1)]
        for body in invalid:
            with self.subTest(body=body):
                self.error(self.flag(body,key="invalid"),422,"validation_failed")
                self.assertEqual(self.store.state,before)
                self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertEqual(self.flag({"day":5,"since":3},key="invalid")[0],200)

    def test_permissions_path_and_key_precede_body(self):
        self.publish()
        before=copy.deepcopy(self.store.state)
        for token,status,code in ((None,401,"unauthenticated"),("bad",401,"unauthenticated"),("scanner",403,"forbidden"),("ops",403,"forbidden"),("team-a",403,"forbidden")):
            with self.subTest(token=token):
                result=self.flag({},"missing",key=None,token=token)
                # The inherited auth contract determines these error codes.
                self.error(result,status,code)
        self.error(self.flag({},"missing",key=None),404,"not_found")
        self.error(self.flag({"day":5,"since":3},key=None),422,"validation_failed")
        self.assertEqual(self.store.state,before)

    def test_state_refusal_precedence_isolation_and_durable_replay(self):
        self.seed_exposure()
        before=self.business_state()
        keys_before=len(self.store.state["idempotency"])
        refusal=self.flag({"day":5,"since":2},key="before",raw=True)
        self.error((refusal[0],json.loads(refusal[1])),409,"before_publication")
        self.assertEqual(self.business_state(),before)
        self.assertEqual(len(self.store.state["idempotency"]),keys_before+1)
        self.assertEqual(self.req("POST","/releases",{"package":"advance","version":"1.0.0","day":6},"feed")[0],201)
        before=self.business_state()
        self.error(self.flag({"day":5,"since":2},key="stale"),409,"stale_time")
        self.assertEqual(self.business_state(),before)
        self.assertEqual(self.flag({"day":6,"since":3})[0],200)
        before=self.business_state()
        self.error(self.flag({"day":6,"since":2},key="already"),409,"already_exploited")
        self.assertEqual(self.business_state(),before)
        self.server.store=self.store=Store(self.store.path)
        self.assertEqual(self.flag({"day":5,"since":2},key="before",raw=True),refusal)
        self.assertEqual(self.business_state(),before)
        self.error(self.flag({"day":6,"since":3},key="before"),409,"idempotency_key_reuse")

    def test_replay_exact_bytes_reuse_and_stable_caller_identity(self):
        self.publish(); self.publish("OTHER")
        body={"day":5,"since":3}
        original=self.flag(body,key="shared",raw=True)
        self.assertEqual(original[0],200)
        # Same key in another caller's namespace succeeds.
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":6,"packages":[]},"scanner","shared")[0],200)
        self.assertEqual(self.req("POST","/tokens",{"role":"feed","token":"rotated","day":9},"ops")[0],200)
        self.assertEqual(self.flag(dict(reversed(list(body.items()))),key="shared",raw=True,token="rotated"),original)
        for changed,aid in (({"day":5,"since":4},"ADV"),({"day":5},"ADV"),(body,"OTHER"),({"day":6,"since":3},"ADV")):
            with self.subTest(body=changed,aid=aid):
                self.error(self.flag(changed,aid,key="shared",token="rotated"),409,"idempotency_key_reuse")
        self.error(self.flag(body,key="fresh",token="rotated"),409,"stale_time")

    def test_restart_and_export_import_keep_since_shape_and_history(self):
        self.seed_exposure()
        body={"day":8,"since":4}
        original=self.flag(body,key="flag",raw=True)
        self.assertEqual(original[0],200)
        exported=self.req("GET","/_test/export")[1]
        self.server.store=self.store=Store(self.store.path)
        self.assertEqual(self.store.export(),exported)
        self.assertEqual(self.req("POST","/_test/reset",config())[0],204)
        self.assertEqual(self.req("POST","/_test/import",exported)[0],204)
        self.assertEqual(self.store.export(),exported)
        self.assertEqual(self.flag(body,key="flag",raw=True),original)
        item=self.req("GET","/advisories/ADV",token="ops")[1]["advisory"]
        self.assertEqual(item["exploited_day"],4)
        self.assertIsNone(item["amended_day"]); self.assertIsNone(item["withdrawn_day"])

    def test_import_optional_day_validation_in_current_and_history(self):
        self.publish(); self.assertEqual(self.flag({"day":8,"since":4})[0],200)
        exported=self.store.export()
        for field in ("amended_day","withdrawn_day"):
            for history in (False,True):
                for bad in (True,False,1.0,"4",[],{},-1,2,9):
                    with self.subTest(field=field,history=history,bad=bad):
                        candidate=copy.deepcopy(exported)
                        target=candidate["history"][-1]["state"] if history else candidate
                        target["advisories"]["ADV"][field]=bad
                        self.error(self.req("POST","/_test/import",candidate),422,"validation_failed")
                        self.assertEqual(self.store.export(),exported)
            for good in (None,3,8):
                candidate=copy.deepcopy(exported)
                candidate["advisories"]["ADV"][field]=good
                self.assertEqual(self.req("POST","/_test/import",candidate)[0],204)
                self.assertEqual(self.store.state["advisories"]["ADV"][field],good)
                self.assertEqual(self.req("POST","/_test/import",exported)[0],204)

    def test_genuine_stage3_import_preserves_legacy_publication_and_flag_bytes(self):
        root=Path(__file__).resolve().parents[2]
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1",0)); port=reservation.getsockname()[1]
        env={**os.environ,"PORT":str(port),"STATE_PATH":str(Path(self.tmp.name)/"stage3.json"),"PYTHONPATH":str(root/"stage-3")}
        proc=subprocess.Popen([sys.executable,"-m","exposure_service"],cwd=root/"stage-3",env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        def stop():
            if proc.poll() is None: proc.terminate()
            proc.communicate(timeout=5)
        self.addCleanup(stop)
        import http.client
        def old(method,path,body=None,token=None,key=None):
            conn=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
            headers={}
            if token: headers["Authorization"]="Bearer "+token
            if key: headers["Idempotency-Key"]=key
            conn.request(method,path,None if body is None else json.dumps(body),headers)
            response=conn.getresponse(); result=response.status,response.read(); conn.close(); return result
        for _ in range(100):
            try:
                if old("GET","/health")[0]==200: break
            except OSError: time.sleep(.02)
        else: self.fail("Stage 3 service failed readiness")
        self.assertEqual(old("POST","/_test/reset",config())[0],204)
        body={"advisory_id":"ADV","package":"pkg","ranges":[{"introduced":None,"fixed":None}],"severity":60,"likelihood":100,"day":3}
        publication=old("POST","/advisories",body,"feed","publish")
        self.assertEqual(publication[0],201)
        self.assertEqual(old("POST","/advisories",{**body,"advisory_id":"OTHER"},"feed","other")[0],201)
        flag=old("POST","/advisories/ADV/exploited",{"day":5},"feed","flag")
        self.assertEqual(flag[0],200)
        legacy=json.loads(old("GET","/_test/export")[1])
        self.assertNotIn("amended_day",legacy["advisories"]["ADV"])
        self.assertNotIn("withdrawn_day",legacy["advisories"]["ADV"])
        self.assertEqual(self.req("POST","/_test/import",legacy)[0],204)
        self.assertEqual(self.store.state["idempotency"],legacy["idempotency"])
        self.assertEqual(self.store.state["history"],legacy["history"])
        expected={**legacy["advisories"]["ADV"],"amended_day":None,"withdrawn_day":None}
        self.assertEqual(self.req("GET","/advisories/ADV",token="ops"),(200,{"advisory":expected}))
        self.server.store=self.store=Store(self.store.path)
        self.assertEqual(self.req("POST","/advisories",body,"feed","publish",True),publication)
        self.assertEqual(self.flag({"day":5},key="flag",raw=True),flag)
        self.assertEqual(self.store.state["idempotency"],legacy["idempotency"])
        self.assertEqual(self.req("POST","/releases",{"package":"later","version":"1.0.0","day":8},"feed")[0],201)
        self.assertEqual(self.req("POST","/advisories",body,"feed","publish",True),publication)
        self.assertEqual(self.flag({"day":5},key="flag",raw=True),flag)
        # Fresh exploit response on an imported untouched legacy record gains shape.
        self.assertEqual(self.req("POST","/_test/import",legacy)[0],204)
        result=self.flag({"day":6,"since":3},aid="OTHER",key="new")
        self.assertEqual(result,(200,{"advisory":{**expected,"advisory_id":"OTHER","exploited_day":3}}))


if __name__ == "__main__": unittest.main()
