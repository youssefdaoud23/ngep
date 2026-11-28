import tempfile
import unittest
from pathlib import Path

import database
import workflow_store as store
from test_native_workflow import fixture


class WorkflowStoreTest(unittest.TestCase):
    def test_additive_init_and_persistent_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.db"
            c=database.connect(path)
            try:
                c.execute("CREATE TABLE old_fixture(id TEXT PRIMARY KEY)")
                c.execute("INSERT INTO old_fixture VALUES(?)",("preserved",))
                c.commit()
                store.initialize(c)
                c.commit()
                created=store.create(c,fixture())
                c.commit()
                ident=created["id"]
                self.assertEqual(created["draft_revision"],1)
                self.assertEqual(created["published"],0)
                first=store.publish(c,ident,1)
                c.commit()
                self.assertEqual(first["published"],1)
                self.assertEqual(first["draft_revision"],2)
                with self.assertRaises(store.Conflict):
                    store.publish(c,ident,1)
                c.rollback()
                changed=fixture();changed["name"]="New draft name"
                changed["nodes"][1]["right"]["literal"]=2000
                saved=store.save(c,ident,changed,2)
                c.commit()
                self.assertEqual(saved["draft_revision"],3)
                self.assertEqual(store.snapshot(c,ident,1)["graph"]["name"],"Approval routing")
                second=store.publish(c,ident,3)
                c.commit()
                self.assertEqual(second["published"],2)
                self.assertEqual(second["draft_revision"],4)
                self.assertEqual(len(store.history(c,ident)["versions"]),2)
                self.assertEqual(store.simulate(c,ident,1,{"amount":1200})["output"],{"route":"manual review"})
                self.assertEqual(store.simulate(c,ident,2,{"amount":1200})["output"],{"route":"automatic"})
            finally:c.close()
            c=database.connect(path)
            try:
                store.initialize(c)
                c.commit()
                self.assertEqual(store.get(c,ident),second)
                self.assertEqual(c.execute("SELECT id FROM old_fixture").fetchone()[0],"preserved")
                self.assertEqual(store.list_workflows(c)["workflows"][0]["id"],ident)
                self.assertIsNone(store.snapshot(c,ident,3))
                self.assertIsNone(store.get(c,"missing"))
            finally:c.close()
