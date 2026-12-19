"""4E2a: plan copy ownership, HTTP isolation, and atomic publication."""
from contextlib import contextmanager
import copy
import json
import os
import stat
import unittest
from unittest.mock import patch

from exposure_service import mutations
from exposure_service.store import IMAGE_FIELDS, Store
from tests import test_s4_c2b2_late_scans as late
from tests.test_foundation import config


SHARED_DAY = 5
PLAN_DAY = 6
PLAN = "/plans", {"day": PLAN_DAY, "slots": 2}, "ops", "plan"
PACKAGES = [dict(late.VULNERABLE, package="aux"), late.VULNERABLE]
EXPECTED_PLAN = {"day": PLAN_DAY, "slots": 2, "upgrades": [
    {**pkg, "deployment_id": "dep", "version": "2.0.0"} for pkg in PACKAGES
]}
RISK_PATHS = ("/exposures", "/summary")


class PlanCopyTests(unittest.TestCase):
    setUp = late.LateScanTests.setUp
    tearDown = late.LateScanTests.tearDown
    req = late.LateScanTests.req
    post = late.LateScanTests.post
    reopen = late.LateScanTests.reopen
    assert_error = late.LateScanTests.assert_error

    def seed(self):
        for pkg, severity in zip(reversed(PACKAGES), (90, 70)):
            name = pkg["package"]
            self.post(late.release(1, pkg, key=f"{name}-old"), 201)
            self.post(late.release(1, dict(pkg, version="2.0.0"), key=f"{name}-fixed"), 201)
            self.post(("/advisories", {"day": 1, "advisory_id": name, "package": name,
                       "ranges": [{"introduced": None, "fixed": "2.0.0"}],
                       "severity": severity, "likelihood": 100}, "feed", f"adv-{name}"), 201)
        self.post(late.scan(2, *reversed(PACKAGES), key="initial-scan"), 200)
        self.post((late.DEP_PATH + "/changes", {"day": SHARED_DAY, "criticality": 4},
                   "ops", "change"), 200)
        self.post(late.release(PLAN_DAY, dict(late.VULNERABLE, package="clock"), key="clock"), 201)

    @contextmanager
    def using_store(self, store):
        original = self.store
        self.server.store = self.store = store
        try:
            yield
        finally:
            self.server.store = self.store = original

    def raw_get(self, path, token=None):
        status, body = self.req("GET", path, token=token, raw_response=True)
        self.assertEqual(status, 200, body)
        return body

    def raw_export(self):
        return self.raw_get("/_test/export")

    def views(self, day=None, *, known=None):
        query = "" if day is None else f"?as_of={day}"
        paths = (late.DEP_PATH, *RISK_PATHS)
        if known is not None:
            query += f"&known={known}"
            paths = RISK_PATHS  # Only exposures and summary support known.
        return tuple(self.raw_get(path + query, "ops") for path in paths)

    def view_set(self):
        return (self.views(), self.views(SHARED_DAY),
                self.views(SHARED_DAY, known=SHARED_DAY), self.views(2))

    @contextmanager
    def no_writes(self):
        state, exported, disk = self.store.state, self.raw_export(), self.store.path.read_bytes()
        with patch.object(self.store, "replace", wraps=self.store.replace) as replace:
            yield
        replace.assert_not_called()
        self.assertIs(self.store.state, state)
        self.assertEqual(self.raw_export(), exported)
        self.assertEqual(self.store.path.read_bytes(), disk)

    def assert_detached(self, actual, original):
        """Check mutable JSON identities, including those nested in records."""
        if isinstance(original, dict):
            self.assertIsNot(actual, original)
            for key, value in original.items():
                self.assert_detached(actual[key], value)
        elif isinstance(original, list):
            self.assertIsNot(actual, original)
            for index, value in enumerate(original):
                self.assert_detached(actual[index], value)

    def assert_plan_append(self, before, response):
        after = json.loads(self.raw_export())
        self.assertEqual(response[0], 201)
        self.assertEqual(json.loads(response[1]), {"plan": EXPECTED_PLAN})
        self.assertEqual(after["format"], 2)
        self.assertEqual(after["day"], PLAN_DAY)
        key = late.replay_key(*PLAN[2:])
        record = {"request": {"path": PLAN[0], "body": PLAN[1]},
                  "response": {"status": 201, "body": response[1].decode()}}
        self.assertEqual(after["idempotency"], {**before["idempotency"], key: record})
        self.assertEqual(after["plans"], {**before["plans"], str(PLAN_DAY): EXPECTED_PLAN})
        self.assertEqual(after["moments"], before["moments"] + [
            {"day": PLAN_DAY, "position": len(before["moments"]), "replay_key": key}])
        self.assertEqual(after["history"][:-1], before["history"])
        fields = (*IMAGE_FIELDS, "acceptances") if "acceptances" in after else IMAGE_FIELDS
        self.assertEqual(after["history"][-1], {"day": PLAN_DAY, "state": {
            "format": 1, **{name: after[name] for name in fields}}})
        changed = {"idempotency", "plans", "moments", "history"}
        self.assertEqual({k: v for k, v in after.items() if k not in changed},
                         {k: v for k, v in before.items() if k not in changed})
        self.assertEqual(self.store.state, after)
        self.assertEqual(json.loads(self.store.path.read_bytes()), after)

    def assert_only_refusal(self, request, code, *, drafts):
        original = self.store.state
        before = copy.deepcopy(original)
        key = late.replay_key(*request[2:])
        self.assertNotIn(key, before["idempotency"])
        with patch.object(mutations, "_copy_plan_candidate", wraps=mutations._copy_plan_candidate) as draft:
            response = self.post(request, 409)
        self.assert_error(response, code)
        self.assertEqual(draft.call_count, drafts)
        before["idempotency"][key] = {"request": {"path": request[0], "body": request[1]},
                                      "response": {"status": 409, "body": response[1].decode()}}
        self.assertEqual(json.loads(self.raw_export()), before)
        self.assertEqual(json.loads(self.store.path.read_bytes()), before)
        self.assert_detached(self.store.state["history"], original["history"])
        self.assert_detached(self.store.state["baseline"], original["baseline"])
        return response

    def assert_replays(self, *cases):
        with self.no_writes(), patch.object(mutations, "_copy_plan_candidate") as draft:
            for request, response in cases:
                self.assertEqual(self.post(request, response[0]), response)
        draft.assert_not_called()

    def test_candidate_ownership(self):
        class PublishedImage(dict):
            def __deepcopy__(self, memo):
                raise AssertionError("candidate copy traversed a published image")

        def mutate_all(value):
            if isinstance(value, dict):
                for child in value.values():
                    mutate_all(child)
                value["__candidate_only__"] = True
            elif isinstance(value, list):
                for child in value:
                    mutate_all(child)
                value.append("candidate only")

        self.seed()
        original = self.store.state
        before = copy.deepcopy(original)
        # Use the live state's complete shape, with guarded images for both
        # kinds of published state. Never modify the running store to do this.
        source = {**original, "history": [PublishedImage(entry) for entry in original["history"]],
                  "baseline": {**original["baseline"],
                               "state": PublishedImage(original["baseline"]["state"])}}
        candidate = mutations._copy_plan_candidate(source)
        self.assertEqual(candidate, before)
        self.assertIsNot(candidate, source)
        self.assertIsNot(candidate["history"], source["history"])
        self.assertIsNot(candidate["baseline"], source["baseline"])
        for copied, published in zip(candidate["history"], source["history"]):
            self.assertIs(copied, published)
        self.assertIs(candidate["baseline"]["state"], source["baseline"]["state"])
        for name in before.keys() - {"history", "baseline"}:
            self.assert_detached(candidate[name], source[name])
            mutate_all(candidate[name])
        candidate["history"].clear()
        candidate["baseline"].clear()
        candidate["day"] += 1
        self.assertEqual(source, before)
        self.assertEqual(original, before)

    def test_same_day_plan_and_late_scan_isolation(self):
        self.seed()
        original = self.store.state
        raw_before, disk_before = self.raw_export(), self.store.path.read_bytes()
        before = json.loads(raw_before)
        self.assertEqual(before["day"], PLAN_DAY)
        with self.no_writes():
            before_views = self.view_set()
        _, historical, pinned, early = before_views
        self.assertEqual(historical[1:], pinned)
        self.assertEqual(json.loads(historical[0])["deployment"]["packages"], PACKAGES)
        self.assertEqual(len(json.loads(historical[1])["exposures"]), 2)
        self.assertEqual(json.loads(historical[2])["risk"], 640)

        control_path = self.store.path.with_name("full-copy.json")
        control_path.write_bytes(disk_before)
        with self.using_store(Store(control_path)):
            self.assertEqual(self.raw_export(), raw_before)
            with patch.object(mutations, "_copy_plan_candidate", wraps=copy.deepcopy) as full_copy:
                control_response = self.post(PLAN, 201)
            full_copy.assert_called_once()
            control_export = self.raw_export()

        response = self.post(PLAN, 201)
        self.assertEqual(response, control_response)
        self.assertEqual(self.raw_export(), control_export)
        self.assert_plan_append(before, response)
        planned = self.store.state
        planned_export = json.loads(control_export)
        self.assertIsNot(planned["history"], original["history"])
        self.assertIsNot(planned["baseline"], original["baseline"])
        self.assertIs(planned["baseline"]["state"], original["baseline"]["state"])
        for after_entry, before_entry in zip(planned["history"][:-1], original["history"]):
            self.assertIs(after_entry, before_entry)
        for name in original.keys() - {"history", "baseline"}:
            self.assert_detached(planned[name], original[name])
        appended = planned["history"][-1]["state"]
        self.assertIsNot(appended, planned)
        for name in appended.keys() - {"format"}:
            self.assert_detached(appended[name], planned[name])
        with self.no_writes():
            self.assertEqual(self.view_set(), before_views)

        shared_index = next(i for i, item in enumerate(original["history"]) if item["day"] == SHARED_DAY)
        shared = original["history"][shared_index]["state"]
        self.assertIs(planned["history"][shared_index]["state"], shared)
        self.assertEqual(shared["scans"]["dep"]["last_scan_day"], 2)
        self.post(late.scan(4, key="late-scan"), 200)
        corrected = self.store.state
        rewritten = next(item["state"] for item in corrected["history"] if item["day"] == SHARED_DAY)
        self.assertIsNot(rewritten, shared)
        self.assertEqual(rewritten["scans"]["dep"], {"packages": [], "last_scan_day": 4})
        self.assertEqual(rewritten["exposures"], {})
        self.assertEqual(corrected["day"], PLAN_DAY)
        self.assertEqual(corrected["moments"][:-1], planned_export["moments"])
        self.assertEqual(corrected["moments"][-1]["day"], 4)
        self.assertEqual(corrected["plans"], planned_export["plans"])
        with self.no_writes():
            corrected_views = self.view_set()
        self.assertEqual(original, before)
        self.assertEqual(planned, planned_export)
        current, historical, actual_pinned, actual_early = corrected_views
        self.assertEqual(actual_pinned, pinned)
        self.assertEqual(actual_early, early)
        for day, view in ((PLAN_DAY, current), (SHARED_DAY, historical)):
            deployment, exposures, summary = map(json.loads, view)
            self.assertEqual(deployment["deployment"]["last_scan_day"], 4)
            self.assertEqual(deployment["deployment"]["packages"], [])
            self.assertEqual(exposures, {"exposures": [], "has_more": False})
            self.assertEqual(summary, {"day": day, "open_exposures": 0, "overdue": 0,
                                       "exploited_open": 0, "risk": 0})

        stale = "/plans", {"day": SHARED_DAY, "slots": 2}, "ops", "stale"
        already = (*PLAN[:3], "already")
        stale_response = self.assert_only_refusal(stale, "stale_time", drafts=0)
        already_response = self.assert_only_refusal(already, "already_planned", drafts=1)
        saved_export = self.raw_export()
        replays = ((PLAN, response), (stale, stale_response), (already, already_response))

        def check_checkpoint():
            with self.no_writes():
                self.assertEqual(self.raw_export(), saved_export)
                self.assertEqual(self.view_set(), corrected_views)
            self.assert_replays(*replays)

        check_checkpoint()
        self.reopen()
        check_checkpoint()
        with self.using_store(Store(self.store.path.with_name("imported.json"))):
            self.assertEqual(self.req("POST", "/_test/reset", config()), (204, None))
            self.assertEqual(self.req("POST", "/_test/import", json.loads(saved_export)), (204, None))
            check_checkpoint()
            self.reopen()
            check_checkpoint()

    def test_replace_failure_leaves_plan_key_free_for_one_commit(self):
        self.seed()
        original, raw_before = self.store.state, self.raw_export()
        before = json.loads(raw_before)
        path = self.store.path
        disk = path.read_bytes()
        mode_before = stat.S_IMODE(path.stat().st_mode)

        def fail_replace(source, target):
            self.assertEqual(stat.S_IMODE(os.stat(source).st_mode), 0o600)
            self.assertEqual(target, path)
            raise OSError("injected replace failure")

        with patch.object(os, "replace", side_effect=fail_replace) as replace:
            self.assert_error(self.post(PLAN, 500), "storage_error")
        replace.assert_called_once()
        self.assertIs(self.store.state, original)
        self.assertEqual(original, before)
        self.assertEqual(self.raw_export(), raw_before)
        self.assertEqual(path.read_bytes(), disk)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), mode_before)
        self.assertCountEqual(path.parent.iterdir(), [path])
        self.assertNotIn(late.replay_key(*PLAN[2:]), original["idempotency"])

        with patch.object(self.store, "replace", wraps=self.store.replace) as commit:
            response = self.post(PLAN, 201)
        commit.assert_called_once()
        self.assert_plan_append(before, response)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assert_replays((PLAN, response))

    def test_directory_fsync_failure_leaves_plan_published_for_retry(self):
        self.seed()
        before = json.loads(self.raw_export())
        events = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd):
            mode = os.fstat(fd).st_mode
            if stat.S_ISDIR(mode):
                events.append("directory fsync")
                raise OSError("injected directory fsync failure")
            self.assertTrue(stat.S_ISREG(mode))
            real_fsync(fd)
            events.append("file fsync")

        def replace(source, target):
            real_replace(source, target)
            events.append("replace")

        with patch.object(os, "fsync", side_effect=fsync), patch.object(os, "replace", side_effect=replace):
            self.assert_error(self.post(PLAN, 500), "storage_error")
        self.assertEqual(events, ["file fsync", "replace", "directory fsync"])
        path = self.store.path
        self.assertCountEqual(path.parent.iterdir(), [path])
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        stored = self.store.state["idempotency"][late.replay_key(*PLAN[2:])]["response"]
        success = stored["status"], stored["body"].encode()
        self.assert_plan_append(before, success)
        exported, disk = self.raw_export(), path.read_bytes()
        self.assert_replays((PLAN, success))
        self.reopen()
        self.assertEqual(self.raw_export(), exported)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assert_replays((PLAN, success))
