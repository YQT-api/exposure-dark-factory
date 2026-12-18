import hashlib
import http.client
import json
import unittest
from tests.test_foundation import HTTPTests

class FreezeTests(HTTPTests):
    def request(self, method, path, body=None, token=None, raw=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=3)
        ident=json.dumps([method,path,body],sort_keys=True,separators=(",",":")).encode()
        headers={"Idempotency-Key":"f-"+hashlib.sha256(ident).hexdigest()}
        if token: headers["Authorization"]="Bearer "+token
        data=raw if raw is not None else (None if body is None else json.dumps(body).encode())
        conn.request(method,path,body=data,headers=headers); response=conn.getresponse(); payload=response.read(); conn.close()
        return response.status,json.loads(payload) if payload else None

    def test_freeze_auth_validation_order_and_retry(self):
        body={"deployment_id":"dep","from":1,"until":2,"day":0}
        self.assertEqual(self.request("POST","/freezes",body)[0],401)
        self.assertEqual(self.request("POST","/freezes",body,"feed")[0],403)
        self.assertEqual(self.request("POST","/freezes",{**body,"from":1,"until":0},"team-a")[0],422)
        self.assertEqual(self.request("POST","/freezes",{**body,"deployment_id":"missing"},"team-a")[0],404)
        self.assertEqual(self.request("POST","/freezes",{**body,"from":-1},"team-a")[0],422)
        first=self.request("POST","/freezes",body,"team-a")
        self.assertEqual(first[0],201); self.assertEqual(self.request("POST","/freezes",body,"team-a"),first)
        self.assertEqual(self.request("POST","/freezes",{**body,"deployment_id":"dep","day":1},"team-b")[0],404)

    def test_inclusive_accumulated_freezes_exclude_plan(self):
        # Make every day an eligible deployment window so unfrozen days have
        # the same otherwise-eligible upgrade to compare against.
        self.assertEqual(self.request(
            "POST", "/deployments/dep/changes",
            {"day": 0, "windows": [0, 1, 2, 3, 4, 5, 6]}, "ops")[0], 200)
        for v in ("1.0.0","2.0.0"):
            self.assertEqual(self.request("POST","/releases",{"package":"pkg","version":v,"day":0},"feed")[0],201)
        advisory={"advisory_id":"vuln","package":"pkg","ranges":[{"introduced":None,"fixed":"2.0.0"}],"severity":90,"likelihood":0,"day":0}
        self.assertEqual(self.request("POST","/advisories",advisory,"feed")[0],201)
        self.assertEqual(self.request("POST","/deployments/dep/scans",{"day":0,"packages":[{"package":"pkg","version":"1.0.0"}]},"scanner")[0],200)
        for start,end in ((2,3),(4,4)):
            self.assertEqual(self.request("POST","/freezes",{"deployment_id":"dep","from":start,"until":end,"day":0},"ops")[0],201)
        expected_upgrade=[{"deployment_id":"dep","package":"pkg","version":"2.0.0","ecosystem":"plain"}]
        for day in (1,2,3,4,5):
            status,result=self.request("POST","/plans",{"day":day,"slots":1},"ops")
            self.assertEqual(status,201)
            expected=[] if day in (2,3,4) else expected_upgrade
            self.assertEqual(result["plan"]["upgrades"],expected)

if __name__ == '__main__': unittest.main()
