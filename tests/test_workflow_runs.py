import tempfile
import unittest
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor

import database
import workflow_store as store
import workflow_runs as runs
import native_workflow as engine
from test_native_workflow import fixture


class DurableRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.db"
        with self.db() as c:
            store.initialize(c);runs.initialize(c)
            self.workflow=store.create(c,fixture())["id"]
        with self.db() as c:store.publish(c,self.workflow,1)

    @contextmanager
    def db(self):
        c=database.connect(self.path)
        try:
            with c:yield c
        finally:c.close()

    def reserve(self,key="a"*32,inputs=None,actor="fixture",version=1):
        with self.db() as c:return runs.reserve(c,self.workflow,version,actor,key,{"amount":1200} if inputs is None else inputs)

    def test_pinned_run_and_idempotency(self):
        r,created=self.reserve()
        self.assertTrue(created)
        self.assertEqual(self.reserve(),(r,False))
        with self.assertRaises(store.Conflict):self.reserve(inputs={"amount":1})
        with self.assertRaises(store.Conflict):self.reserve(version=2)
        changed=fixture();changed["nodes"][1]["right"]["literal"]=2000
        with self.db() as c:store.save(c,self.workflow,changed,2)
        with self.db() as c:store.publish(c,self.workflow,3)
        self.assertTrue(runs.run_one(self.db))
        with self.db() as c:
            result=runs.detail(c,r["id"])
            self.assertEqual(result["status"],"completed")
            self.assertEqual(result["version"],1)
            self.assertEqual(result["result"]["output"],{"route":"manual review"})
            self.assertEqual(len(result["trace"]),4)
            self.assertNotIn("inputs",result)
            self.assertNotIn("request_id",result)
        self.assertFalse(runs.run_one(self.db))
        self.assertTrue(self.reserve(actor="different")[1])
        self.assertEqual(self.reserve(key="b"*32,version=3),(None,False))
        with self.assertRaises(ValueError):self.reserve(version=True)
        with self.assertRaises(ValueError):self.reserve(inputs={"amount":[]})

    def test_concurrent_claims_and_restart_recovery(self):
        r,_=self.reserve()
        def claim():
            with self.db() as c:return runs.claim(c)
        with ThreadPoolExecutor(max_workers=2) as pool:claimed=list(pool.map(lambda _:claim(),range(2)))
        self.assertEqual(sum(j is not None for j in claimed),1)
        first=next(j for j in claimed if j)
        with self.db() as c:runs.initialize(c,recover=False)
        with self.db() as c:self.assertEqual(runs.detail(c,r["id"])["status"],"running")
        with self.db() as c:runs.initialize(c)
        second=claim()
        self.assertEqual(second["attempts"],2)
        result=engine.simulate(first["graph"],{"amount":1200})
        with self.db() as c:self.assertFalse(runs.finish(c,first,result))
        # Roll back the result and receipts together, then recover.
        with self.assertRaises(RuntimeError):
            with self.db() as c:
                self.assertTrue(runs.finish(c,second,result))
                raise RuntimeError("fixture interruption")
        with self.db() as c:
            self.assertEqual(runs.detail(c,r["id"])["trace"],[])
            runs.initialize(c)
        third=claim()
        self.assertEqual(third["attempts"],3)
        with self.db() as c:runs.initialize(c)
        with self.db() as c:
            result=runs.detail(c,r["id"])
            self.assertEqual(result["status"],"failed")
            self.assertIn("recovery limit",result["result"]["error"])
        self.assertFalse(runs.run_one(self.db))

    def test_missing_inputs_terminal_failure(self):
        r,_=self.reserve(inputs={})
        self.assertTrue(runs.run_one(self.db))
        with self.db() as c:
            result=runs.detail(c,r["id"])
            self.assertEqual(result["status"],"failed")
            self.assertEqual(result["trace"][-1]["outcome"],"failed")
            self.assertEqual(result["attempts"],1)
