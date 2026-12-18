import copy, http.client, json, tempfile, threading, unittest
from pathlib import Path
from exposure_service.http import Server
from exposure_service.store import Store, initial_state, validate_state
from exposure_service.validation import APIError
from tests.test_foundation import config

class HistoryTests(unittest.TestCase):
 def test_initial_snapshot_and_validation(self):
  state=initial_state(config()); state['history']=[{'day':0,'state':{k:copy.deepcopy(v) for k,v in state.items() if k not in ('history','history_floor')}}]
  validate_state(state)
  bad=copy.deepcopy(state); bad['history'][0]['day']=1
  with self.assertRaises(Exception): validate_state(bad)
 def test_import_stage2_floor_and_roundtrip_restart(self):
  with tempfile.TemporaryDirectory() as d:
   store=Store(Path(d)/'s.json'); legacy=initial_state(config()); legacy['day']=5
   store.import_state(legacy); self.assertEqual(store.state['history_floor'],5)
   exported=store.export(); store.import_state(exported)
   self.assertEqual(store.export(),exported)
   restarted=Store(store.path); self.assertEqual(restarted.export(),exported)
 def test_reject_nested_history(self):
  state=initial_state(); state['history']=[{'day':0,'state':{'history':[]}}]
  with self.assertRaises(Exception): validate_state(state)


class HistorySnapshotTests(unittest.TestCase):
    """Unit level: the foundation keys, their validation, and the
    document upgrade applied on import and on restart."""

    def snapshot(self, day=0):
        state=initial_state(config()); state["day"]=day
        return {k:copy.deepcopy(v) for k,v in state.items() if k not in ("history","history_floor")}

    def document(self, history, floor=0, day=0):
        state=initial_state(config()); state["day"]=day
        state["history"]=copy.deepcopy(history); state["history_floor"]=floor
        return state

    def test_initial_state_carries_foundation(self):
        state=initial_state(config())
        self.assertEqual(state["history"],[]); self.assertEqual(state["history_floor"],0)
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"s.json"); store.reset(config())
            self.assertEqual(store.export(),initial_state(config()))
            # An untouched day-0 store restarts byte-identical.
            self.assertEqual(Store(store.path).export(),store.export())

    def test_restart_upgrades_pre_foundation_state_file(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"old.json"
            old=initial_state(config()); old["day"]=4
            old.pop("history"); old.pop("history_floor")
            path.write_text(json.dumps(old),encoding="utf-8")
            store=Store(path)
            self.assertEqual(store.state["history_floor"],4)
            self.assertEqual([entry["day"] for entry in store.state["history"]],[4])
            validate_state(store.state)
            fresh=Path(d)/"fresh.json"
            untouched=initial_state(config()); untouched.pop("history"); untouched.pop("history_floor")
            fresh.write_text(json.dumps(untouched),encoding="utf-8")
            store2=Store(fresh)
            self.assertEqual(store2.state["history"],[])
            self.assertEqual(store2.state["history_floor"],0)

    def test_stage2_shaped_import_without_foundation_keys(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"s.json")
            legacy=initial_state(config()); legacy["day"]=5
            legacy.pop("history"); legacy.pop("history_floor")
            store.import_state(legacy)
            self.assertEqual(store.state["history_floor"],5)
            self.assertEqual([entry["day"] for entry in store.state["history"]],[5])
            validate_state(store.state)

    def test_snapshot_with_records_validates(self):
        state=self.document([])
        snap=self.snapshot(day=2)
        snap["releases"]["pkg@1.0.0"]={"package":"pkg","version":"1.0.0","day":2,
                                       "ecosystem":"plain","requires":[]}
        state["day"]=2
        state["history"]=[{"day":2,"state":snap}]
        validate_state(state)

    def test_invalid_history_documents_rejected(self):
        snap=self.snapshot()
        missing_day={k:v for k,v in snap.items() if k!="day"}
        bad=[
            self.document({"day":0}),                          # history not a list
            self.document([{"day":0}]),                        # entry without state
            self.document([{"day":0,"state":snap,"extra":1}]), # entry with extra field
            self.document([{"day":0,"state":{"history":[]}}]), # nested history
            self.document([{"day":0,"state":{"history_floor":0}}]),  # nested floor
            self.document([{"day":0,"state":missing_day}]),    # snapshot without day
            self.document([{"day":-1,"state":snap}]),          # negative entry day
            self.document([{"day":True,"state":snap}]),        # boolean entry day
            self.document([{"day":1,"state":self.snapshot(day=1)}]),          # entry beyond document day
            self.document([{"day":0,"state":self.snapshot(day=1)}],day=1),    # snapshot day mismatch
            self.document([{"day":0,"state":snap}],floor=1,day=1),            # entry before floor
            self.document([],floor=2,day=1),                   # floor beyond day
            self.document([],floor=-1),                        # negative floor
            self.document([],floor="0"),                       # non-integer floor
        ]
        for state in bad:
            with self.subTest(state=repr(state)[:120]):
                with self.assertRaises(APIError):
                    validate_state(state)


class HistoryFlowTests(unittest.TestCase):
    """Live-server: accepted requests are reconstructible per day, the
    floor survives restart and stage-3 export/import round-trips."""

    def setUp(self):
        self.counter=0
        self.tmp=tempfile.TemporaryDirectory(); self.store=Store(Path(self.tmp.name)/"state.json")
        self.server=Server(("127.0.0.1",0),self.store); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.req("POST","/_test/reset",config())
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.tmp.cleanup()
    def req(self,method,path,body=None,token=None,key=None):
        self.counter+=1
        if key is None: key="key-"+str(self.counter)
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=3)
        headers={"Idempotency-Key":key}
        if token: headers["Authorization"]="Bearer "+token
        data=None if body is None else json.dumps(body)
        c.request(method,path,body=data,headers=headers); r=c.getresponse(); raw=r.read(); c.close()
        return r.status,(json.loads(raw) if raw else None)
    def release(self,package,day,version="1.0.0",key=None):
        return self.req("POST","/releases",{"package":package,"version":version,"day":day},"feed",key)

    def test_accepted_requests_reconstructible_per_day(self):
        first=self.release("alpha",1,key="release-alpha")
        self.assertEqual(first[0],201)
        self.assertEqual(self.release("beta",3,version="2.0.0",key="release-beta")[0],201)
        history=self.store.state["history"]
        self.assertEqual([entry["day"] for entry in history],[1,3])
        self.assertEqual(sorted(history[0]["state"]["releases"]),["alpha@1.0.0"])
        self.assertEqual(sorted(history[1]["state"]["releases"]),["alpha@1.0.0","beta@2.0.0"])
        for entry in history: validate_state(entry["state"])
        def at_end_of(day):
            return max((entry for entry in history if entry["day"]<=day),key=lambda entry:entry["day"])["state"]
        self.assertEqual(sorted(at_end_of(1)["releases"]),["alpha@1.0.0"])
        self.assertEqual(sorted(at_end_of(2)["releases"]),["alpha@1.0.0"])
        self.assertEqual(sorted(at_end_of(3)["releases"]),["alpha@1.0.0","beta@2.0.0"])
        # Refusals and replays add no history.
        self.assertEqual(self.req("POST","/releases",{"package":"gamma","version":"not-a-version","day":4},"feed")[0],422)
        self.assertEqual(self.release("alpha",4,key="release-alpha-2")[0],409)
        self.assertEqual(self.release("alpha",1,key="release-alpha"),first)
        self.assertEqual([entry["day"] for entry in self.store.state["history"]],[1,3])
        self.assertEqual(self.store.state["day"],3)

    def test_restart_preserves_history(self):
        self.assertEqual(self.release("pkg",2,key="rel")[0],201)
        exported=self.store.export()
        self.assertEqual(exported["history_floor"],0)
        self.assertEqual([entry["day"] for entry in exported["history"]],[2])
        self.assertEqual(Store(self.store.path).export(),exported)

    def test_export_import_roundtrip_preserves_history(self):
        self.assertEqual(self.release("alpha",1,key="rel1")[0],201)
        self.assertEqual(self.release("beta",3,key="rel3")[0],201)
        exported=self.store.export()
        other=Store(Path(self.tmp.name)/"other.json")
        other.import_state(exported)
        self.assertEqual(other.export(),exported)
        # History keeps growing and keeps round-tripping.
        self.assertEqual(self.release("gamma",5,key="rel5")[0],201)
        grown=self.store.export()
        self.assertEqual([entry["day"] for entry in grown["history"]],[1,3,5])
        second=Store(Path(self.tmp.name)/"second.json")
        second.import_state(grown)
        self.assertEqual(second.export(),grown)
        self.assertEqual(Store(self.store.path).export(),grown)

    def test_stage2_import_floor_survives_restart_roundtrip_and_growth(self):
        legacy=initial_state(config()); legacy["day"]=5
        legacy.pop("history"); legacy.pop("history_floor")
        self.assertEqual(self.req("POST","/_test/import",legacy)[0],204)
        self.assertEqual(self.store.state["history_floor"],5)
        self.assertEqual([entry["day"] for entry in self.store.state["history"]],[5])
        exported=self.store.export()
        self.assertEqual(Store(self.store.path).export(),exported)
        other=Store(Path(self.tmp.name)/"other.json"); other.import_state(exported)
        self.assertEqual(other.export(),exported)
        self.assertEqual(other.state["history_floor"],5)
        # Later mutations keep the lower bound and stack above the snapshot.
        self.assertEqual(self.release("gamma",6,key="rel6")[0],201)
        self.assertEqual(self.store.state["history_floor"],5)
        self.assertEqual([entry["day"] for entry in self.store.state["history"]],[5,6])
        grown=self.store.export()
        third=Store(Path(self.tmp.name)/"third.json"); third.import_state(grown)
        self.assertEqual(third.export(),grown)
        self.assertEqual(third.state["history_floor"],5)
        validate_state(third.state)


if __name__=="__main__":
    unittest.main()