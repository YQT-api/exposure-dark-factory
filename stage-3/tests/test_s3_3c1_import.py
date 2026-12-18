"""Cross-stage import regression. Fixture is exported by an isolated unchanged Stage-2 process via HTTP."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from exposure_service.http import Server
from exposure_service.store import Store
from tests.test_foundation import config

ROOT = Path(__file__).resolve().parents[2]

class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        sock = socket.socket(); sock.bind(("127.0.0.1", 0)); self.port = sock.getsockname()[1]; sock.close()
        env = dict(os.environ, PORT=str(self.port), STATE_PATH=str(Path(self.tmp.name)/"stage2.json"), PYTHONPATH=str(ROOT/"stage-2"))
        self.proc = subprocess.Popen([sys.executable, "-m", "exposure_service"], cwd=ROOT/"stage-2", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                self.call2("GET", "/health"); break
            except OSError: time.sleep(.03)
        else: self.fail("unchanged Stage-2 service failed readiness")
        self.call2("POST", "/_test/reset", config())
        self.server = Server(("127.0.0.1", 0), Store(Path(self.tmp.name)/"stage3.json"))
        import threading
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start(); self.port3=self.server.server_port

    def tearDown(self):
        if hasattr(self,"server"):
            self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.proc.terminate(); self.proc.wait(timeout=5); self.tmp.cleanup()

    def call2(self, method, path, body=None, token=None, key=None): return self._call(self.port,method,path,body,token,key)
    def call3(self, method, path, body=None, token=None, key=None): return self._call(self.port3,method,path,body,token,key)
    def _call(self, port, method, path, body=None, token=None, key=None):
        h={}
        if token: h['Authorization']='Bearer '+token
        if key: h['Idempotency-Key']=key
        raw=None if body is None else json.dumps(body,separators=(',',':')).encode()
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=4); c.request(method,path,body=raw,headers=h); r=c.getresponse(); status=r.status; data=r.read(); c.close(); return status,data

    def test_real_stage2_export_import_ecosystems_quarter_and_replay(self):
        headers=[('plain','same','1.0.0'),('wren','same','1.0.0'),('heron','py','1.0.0'),('crane','mav','1.0.0')]
        for eco,pkg,ver in headers:
            body={'package':pkg,'version':ver,'day':1}
            if eco!='plain': body['ecosystem']=eco
            self.assertEqual(self.call2('POST','/releases',body,'feed',eco)[0],201)
        for aid,pkg,eco in [('a','same','plain'),('b','same','wren')]:
            self.assertEqual(self.call2('POST','/advisories',{'advisory_id':aid,'package':pkg,'ecosystem':eco,'ranges':[{'introduced':None,'fixed':None}],'severity':1,'likelihood':0,'day':1},'feed',aid)[0],201)
        # Completed plan and an independent mutation are already persisted by Stage 2.
        plan={'day':1,'slots':0}; self.assertEqual(self.call2('POST','/plans',plan,'ops','plan-key')[0],201)
        scan={'day':1,'packages':[{'package':'same','version':'1.0.0','ecosystem':'plain'},{'package':'same','version':'1.0.0','ecosystem':'wren'},{'package':'py','version':'1.0.0','ecosystem':'heron'}]}
        self.assertEqual(self.call2('POST','/deployments/dep/scans',scan,'scanner','scan-key')[0],200)
        status,export=self.call2('GET','/_test/export'); self.assertEqual(status,200)
        doc=json.loads(export)
        self.assertIn('ecosystem',doc['releases']['wren/same@1.0.0'])
        self.assertEqual(self.call3('POST','/_test/import',doc)[0],204)
        imported=json.loads(self.call3('GET','/_test/export')[1]); self.assertEqual(imported['day'],doc['day'])
        # Import must preserve Stage-2 replay request/response records exactly.
        self.assertEqual(imported['idempotency'],doc['idempotency'])
        self.assertEqual(set(imported['advisories']), {'a','b'})
        self.assertEqual(imported['advisories']['a']['ecosystem'], 'plain')
        self.assertEqual(imported['advisories']['b']['ecosystem'], 'wren')
        self.assertNotEqual(imported['advisories']['a']['ecosystem'], imported['advisories']['b']['ecosystem'])
        self.assertEqual(imported['scans'], doc['scans'])
        packages=imported['scans']['dep']['packages']
        self.assertEqual({(p['package'],p['ecosystem']) for p in packages}, {('same','plain'),('same','wren'),('py','heron')})
        self.assertEqual(imported['config']['deployments'], doc['config']['deployments'])
        self.assertEqual(imported['config']['deployments'][0]['deployment_id'], 'dep')
        self.assertEqual(imported['exposures'], doc['exposures'])
        self.assertEqual(set(imported['exposures']), {'dep/a','dep/b'})
        self.assertEqual(imported['exposures']['dep/a']['advisory_id'], 'a')
        self.assertEqual(imported['exposures']['dep/b']['advisory_id'], 'b')
        for key,body,path,token in [('plan-key',plan,'/plans','ops'),('scan-key',scan,'/deployments/dep/scans','scanner')]:
            a=self.call2('POST',path,body,token,key); b=self.call3('POST',path,body,token,key); self.assertEqual(b,a)
        before=json.loads(self.call3('GET','/_test/export')[1]); self.assertEqual(before['day'],doc['day']); self.assertEqual(before['plans'],doc['plans']); self.assertEqual(before['scans'],doc['scans'])
        changed=self.call3('POST','/plans',{'day':1,'slots':1},'ops','plan-key'); self.assertEqual(changed[0],409)
        self.assertEqual(imported['releases'], {k: {**v, 'requires': []} for k, v in doc['releases'].items()})
        self.assertEqual({v['ecosystem'] for v in imported['releases'].values()},{'plain','wren','heron','crane'})
        self.assertNotEqual(imported['releases']['same@1.0.0']['ecosystem'],imported['releases']['wren/same@1.0.0']['ecosystem'])
        # Continue imported state with a valid later-day plan mutation.
        later_plan={'day':2,'slots':0}
        self.assertEqual(self.call3('POST','/plans',later_plan,'ops','later-plan')[0],201)
        continued=json.loads(self.call3('GET','/_test/export')[1])
        self.assertEqual(continued['day'],2)
        self.assertEqual(len(continued['plans']),len(doc['plans'])+1)
        self.assertIn('2',continued['plans'])
        for route in ('/exposures', '/summary', '/deployments/dep'):
            with self.subTest(route=route):
                status, raw = self.call3('GET', route + '?as_of=0', token='ops')
                self.assertEqual(status, 422)
                self.assertEqual(json.loads(raw)['error']['code'], 'validation_failed')
                self.assertEqual(self.call3('GET', route + '?as_of=1', token='ops')[0], 200)


if __name__=='__main__': unittest.main()
