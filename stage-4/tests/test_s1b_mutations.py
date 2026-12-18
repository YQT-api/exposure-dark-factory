import copy
import concurrent.futures
import os
import socket
import stat
import subprocess
import sys
import time
from unittest.mock import patch
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from exposure_service.http import Server
from exposure_service.store import Store
from tests.test_foundation import config

class MutationTests(unittest.TestCase):
    def setUp(self):
        self.counter=0
        self.tmp=tempfile.TemporaryDirectory(); self.store=Store(Path(self.tmp.name)/"state.json")
        self.server=Server(("127.0.0.1",0),self.store); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.req("POST","/_test/reset",config())
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.tmp.cleanup()
    def req(self,method,path,body=None,token=None,key="k",raw_response=False):
        self.counter+=1
        if key=="k": key="key-"+str(self.counter)
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=3); headers={} if key is None else {"Idempotency-Key":key}
        if token: headers["Authorization"]="Bearer "+token
        data=None if body is None else json.dumps(body)
        c.request(method,path,body=data,headers=headers); r=c.getresponse(); raw=r.read(); c.close(); return r.status,raw if raw_response else (json.loads(raw) if raw else None)
    def test_feed_scans_exploited_token_and_restart_persistence(self):
        status,result=self.req("POST","/releases",{"package":"pkg","version":"1.0.0","day":1},"feed")
        self.assertEqual(status,201); self.assertEqual(result["release"]["version"],"1.0.0")
        self.assertEqual(self.req("POST","/releases",{"package":"pkg","version":"1.0.0","day":1},"feed","other")[1]["error"]["code"],"already_released")
        advisory={"advisory_id":"ADV-1","package":"pkg","ranges":[{"introduced":None,"fixed":"2.0.0"}],"severity":90,"likelihood":5,"day":1}
        self.assertEqual(self.req("POST","/advisories",advisory,"feed")[0],201)
        self.assertEqual(self.req("POST","/advisories",advisory,"feed","duplicate-advisory")[1]["error"]["code"],"already_exists")
        self.assertEqual(self.req("POST","/advisories/ADV-1/exploited",{"day":2},"feed")[0],200)
        self.assertEqual(self.req("POST","/advisories/ADV-1/exploited",{"day":2},"feed","duplicate-exploited")[1]["error"]["code"],"already_exploited")
        scan={"day":2,"packages":[{"package":"pkg","version":"1.0.0"}]}
        self.assertEqual(self.req("POST","/deployments/dep/scans",scan,"scanner")[0],200)
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":3,"packages":[{"package":"pkg","version":"9.0.0"}]},"scanner")[1]["error"]["code"],"unknown_release")
        token_result=self.req("POST","/tokens",{"role":"feed","token":"new-feed","day":3},"ops")[1]
        self.assertNotIn("new-feed",json.dumps(token_result)); self.assertEqual(token_result["token"],{"role":"feed","day":3})
        reopened=Store(self.store.path); self.assertEqual(reopened.state["releases"],self.store.state["releases"]); self.assertEqual(reopened.state["advisories"],self.store.state["advisories"])
        self.assertEqual(reopened.state["config"]["feed_token"],"new-feed")
    def test_validation_auth_conflicts_and_scan_replacement(self):
        self.assertEqual(self.req("POST","/releases",{},"ops")[0],403)
        self.assertEqual(self.req("POST","/releases",{},"feed")[0],422)
        self.req("POST","/releases",{"package":"pkg","version":"1.0.0","day":1},"feed")
        self.req("POST","/releases",{"package":"pkg","version":"2.0.0","day":1},"feed","k2")
        self.req("POST","/deployments/dep/scans",{"day":1,"packages":[{"package":"pkg","version":"1.0.0"}]},"scanner")
        status,payload=self.req("POST","/deployments/dep/scans",{"day":2,"packages":[{"package":"pkg","version":"2.0.0"}]},"scanner","scan2")
        self.assertEqual(status,200); self.assertEqual(payload["deployment"]["packages"],[{"package":"pkg","version":"2.0.0","ecosystem":"plain"}])
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":3,"packages":[{"package":"pkg","version":"1.0.0"},{"package":"pkg","version":"2.0.0"}]},"scanner","scan3")[0],422)
        self.assertEqual(self.req("POST","/advisories/missing/exploited",{"day":2},"feed")[0],404)
        self.assertEqual(self.req("POST","/tokens",{"role":"feed","token":"feed","day":2},"ops")[1]["error"]["code"],"token_taken")
        self.assertEqual(self.req("POST","/tokens",{"team_id":"missing","token":"new","day":2},"ops")[0],404)

    def release(self, pkg="pkg", day=1, ver="1.0.0", key="k", token="feed", raw=False):
        return self.req("POST", "/releases", {"package":pkg,"version":ver,"day":day}, token,key,raw)

    def advisory(self, day=1):
        return {"advisory_id":"ADV","package":"unreleased","ranges":[{"introduced":"2.0.0","fixed":"10.0.0"}],"severity":100,"likelihood":1000,"day":day}

    def test_exact_objects_and_empty_sorted_scan(self):
        body=self.advisory()
        status,result=self.req("POST","/advisories",body,"feed")
        expected={k:v for k,v in body.items() if k!="day"}
        expected.update(ecosystem="plain",published_day=1,exploited_day=None,amended_day=None,withdrawn_day=None)
        self.assertEqual((status,result),(201,{"advisory":expected}))
        expected["exploited_day"]=2
        self.assertEqual(self.req("POST","/advisories/ADV/exploited",{"day":2},"feed"),(200,{"advisory":expected}))
        for pkg in ["z","a"]:
            self.assertEqual(self.release(pkg,2),(201,{"release":{"package":pkg,"version":"1.0.0","day":2,"ecosystem":"plain","requires":[]}}))
        packages=[{"package":p,"version":"1.0.0","ecosystem":"plain"} for p in ["z","a"]]
        dep=config()["deployments"][0]
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":2,"packages":packages},"scanner"),
                         (200,{"deployment":{**dep,"packages":list(reversed(packages)),"last_scan_day":2}}))
        before=copy.deepcopy(self.store.state)
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":9,"packages":[{"package":"z","version":"9.0.0"}]},"scanner")[0],409)
        self.assertEqual(self.store.state["scans"],before["scans"])
        self.assertEqual(self.store.state["day"],2)
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":3,"packages":[]},"scanner"),
                         (200,{"deployment":{**dep,"packages":[],"last_scan_day":3}}))

    def test_replay_bytes_refusals_reuse_and_immutable_responses(self):
        body=self.advisory()
        first=self.req("POST","/advisories",body,"feed","publish",True)
        self.req("POST","/advisories/ADV/exploited",{"day":4},"feed")
        self.assertEqual(self.req("POST","/advisories",dict(reversed(list(body.items()))),"feed","publish",True),first)
        self.assertIsNone(json.loads(first[1])["advisory"]["exploited_day"])
        self.assertEqual(self.req("POST","/advisories/ADV/exploited",{"day":1},"feed","publish")[1]["error"]["code"],"idempotency_key_reuse")
        self.assertEqual(self.req("POST","/advisories",{**body,"day":2},"feed","publish")[1]["error"]["code"],"idempotency_key_reuse")
        refusal=self.release("later",4,key="refusal",raw=True)
        # First accept one release, then durably refuse a duplicate.
        duplicate=self.release("later",4,key="duplicate",raw=True)
        self.assertEqual(duplicate[0],409)
        scan={"day":4,"packages":[{"package":"missing","version":"1.0.0"}]}
        unknown=self.req("POST","/deployments/dep/scans",scan,"scanner","shared",True)
        self.assertEqual(unknown[0],409)
        self.release("missing",4,key="shared")  # same key, separate caller
        self.assertEqual(self.req("POST","/deployments/dep/scans",scan,"scanner","shared",True),unknown)
        self.release("advance",8)
        self.assertEqual(self.release("later",4,key="refusal",raw=True),refusal)
        self.assertEqual(self.release("later",4,key="duplicate",raw=True),duplicate)
        stale=self.release("stale",1,key="stale",raw=True)
        self.assertEqual(json.loads(stale[1])["error"]["code"],"stale_time")
        self.assertEqual(self.release("stale",1,key="stale",raw=True),stale)
        self.assertEqual(Store(self.store.path).state,self.store.state)

    def test_rotation_history_identity_and_selectors(self):
        original=self.release(key="identity",raw=True)
        for selector,old,new in [({"role":"feed"},"feed","new-feed"),({"role":"scanner"},"scanner","new-scanner"),({"team_id":"alpha"},"team-a","new-team")]:
            status,result=self.req("POST","/tokens",{**selector,"token":new,"day":2},"ops")
            self.assertEqual((status,result),(200,{"token":{**selector,"day":2}}))
            self.assertEqual(self.req("GET","/unknown",token=old)[0],401)
            self.assertEqual(self.req("GET","/unknown",token=new)[0],404)
            for taken in [old,new,"ops","team-b"]:
                self.assertEqual(self.req("POST","/tokens",{**selector,"token":taken,"day":2},"ops")[1]["error"]["code"],"token_taken")
        self.assertEqual(self.release(key="identity",token="new-feed",raw=True),original)
        self.assertEqual(self.req("POST","/deployments/dep/scans",{"day":2,"packages":[]},"new-scanner")[0],200)
        self.assertEqual(self.req("GET","/deployments/dep",token="new-team")[0],200)
        self.assertEqual(self.req("GET","/deployments/dep",token="team-b")[0],404)
        for selectors in [{},{"role":"ops"},{"role":"feed","team_id":"alpha"},{"team_id":None}]:
            self.assertEqual(self.req("POST","/tokens",{**selectors,"token":"unused","day":2},"ops")[0],422)
        self.assertEqual(self.req("POST","/tokens",{"team_id":"missing","token":"unused","day":2},"ops")[0],404)

    def test_body_key_validation_and_precedence(self):
        body={"package":"pkg","version":"1.0.0","day":0}
        for key in [None,"","x"*201]:
            self.assertEqual(self.req("POST","/releases",body,"feed",key)[0],422)
        for key in ["x","x"*200]:
            self.assertEqual(self.req("POST","/releases",{**body,"package":"p"+str(len(key))},"feed",key)[0],201)
        self.release(day=10,key="saved")
        invalid_bodies=[[],None,{**body,"extra":1},{**body,"day":True},{**body,"day":1.0},{**body,"day":-1},{**body,"version":"01.0.0"},{**body,"version":None},{**body,"package":"A"}]
        for bad in invalid_bodies:
            before=copy.deepcopy(self.store.state); disk=self.store.path.read_bytes()
            self.assertEqual(self.req("POST","/releases",bad,"feed","saved")[0],422)
            self.assertEqual(self.store.state,before); self.assertEqual(self.store.path.read_bytes(),disk)
        for change in [{"ranges":[]},{"ranges":[{"introduced":"10.0.0","fixed":"2.0.0"}]},{"severity":True},{"likelihood":1001}]:
            self.assertEqual(self.req("POST","/advisories",{**self.advisory(),**change},"feed")[0],422)
        for token,status in [(None,401),("ops",403),("scanner",404)]:
            self.assertEqual(self.req("POST","/deployments/missing/scans",{},token,key=None)[0],status)
        self.assertEqual(self.release(day=1,key="saved")[1]["error"]["code"],"idempotency_key_reuse")
        self.assertEqual(self.release(day=1)[1]["error"]["code"],"stale_time")
        self.assertEqual(self.store.state["day"],10)

    def test_mutation_failures_before_and_after_replace(self):
        from exposure_service import store as module
        before=copy.deepcopy(self.store.state); disk=self.store.path.read_bytes()
        with patch.object(module.os,"replace",side_effect=OSError("injected")):
            self.assertEqual(self.release(day=5,key="atomic")[0],500)
        self.assertEqual(self.store.state,before); self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertEqual(list(self.store.path.parent.iterdir()),[self.store.path])
        real_sync=module.os.fsync
        def fail_directory(fd):
            if stat.S_ISDIR(module.os.fstat(fd).st_mode): raise OSError("injected directory failure")
            real_sync(fd)
        with patch.object(module.os,"fsync",side_effect=fail_directory):
            self.assertEqual(self.release(day=5,key="atomic")[0],500)
        self.assertEqual(self.store.state,Store(self.store.path).state)
        self.assertEqual(self.store.state["day"],5)
        self.assertEqual(self.release(day=5,key="atomic")[0],201)

    def test_concurrent_mutations_and_same_key(self):
        def publish(i):
            return self.release("p"+str(i),key="parallel-"+str(i),raw=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            results=list(pool.map(publish,range(30)))
        self.assertTrue(all(status==201 for status,_ in results))
        self.assertEqual(len(self.store.state["releases"]),30)
        def repeat(i):
            return self.release("same",key="one",raw=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            results=list(pool.map(repeat,range(10)))
        self.assertTrue(all(result==results[0] for result in results))
        self.assertEqual(len(self.store.state["releases"]),31)
        self.assertEqual(len(self.store.state["idempotency"]),31)
        self.assertEqual(Store(self.store.path).state,self.store.state)

class MutationKillTests(unittest.TestCase):
    def test_acknowledged_mutations_and_retries_survive_sigkill(self):
        with tempfile.TemporaryDirectory() as directory:
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1",0)); port=reservation.getsockname()[1]
            path=Path(directory)/"state.json"
            env={**os.environ,"PORT":str(port),"STATE_PATH":str(path)}
            def request(route,body=None,token=None,key=None,method="POST"):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=2)
                headers={}
                if token: headers["Authorization"]="Bearer "+token
                if key: headers["Idempotency-Key"]=key
                conn.request(method,route,body=None if body is None else json.dumps(body),headers=headers)
                response=conn.getresponse(); result=response.status,response.read(); conn.close(); return result
            def stop(process):
                if process.poll() is None: process.kill()
                process.communicate(timeout=3)
            def start():
                process=subprocess.Popen([sys.executable,"-m","exposure_service"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                self.addCleanup(stop,process)
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    if process.poll() is not None: self.fail(str(process.communicate()))
                    try:
                        if request("/health",method="GET")[0]==200: return process
                    except OSError: time.sleep(.02)
                self.fail("server did not become ready")
            process=start()
            self.assertEqual(request("/_test/reset",config())[0],204)
            release={"package":"pkg","version":"1.0.0","day":1}
            original=request("/releases",release,"feed","release")
            self.assertEqual(original[0],201)
            scan={"day":1,"packages":[{"package":"absent","version":"1.0.0"}]}
            refusal=request("/deployments/dep/scans",scan,"scanner","refusal")
            self.assertEqual(json.loads(refusal[1])["error"]["code"],"unknown_release")
            self.assertEqual(request("/tokens",{"role":"feed","token":"rotated","day":3},"ops","rotate")[0],200)
            stop(process)
            self.assertEqual(process.returncode,-9)
            committed=json.loads(path.read_text())
            restarted=start()
            self.assertEqual(request("/releases",release,"feed","release")[0],401)
            self.assertEqual(request("/releases",release,"rotated","release"),original)
            self.assertEqual(request("/deployments/dep/scans",scan,"scanner","refusal"),refusal)
            self.assertEqual(request("/releases",release,"rotated","fresh")[1],b'{"error":{"code":"stale_time","message":"stale time"}}')
            self.assertIn("pkg@1.0.0",committed["releases"])
            self.assertEqual(committed["day"],3)
            self.assertEqual(len(committed["idempotency"]),3)
            stop(restarted)
