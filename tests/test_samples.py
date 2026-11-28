import unittest
import tempfile
from pathlib import Path
import database, studio, samples, workflow_store, native_workflow, analytics, business_rules


class SampleTest(unittest.TestCase):
    def test_samples_are_independent_and_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=database.connect(Path(tmp)/"sample.db")
            try:
                studio.initialize_schema(c,recover=False)
                c.commit()
                def create(name):
                    result=samples.create(c,name,studio.validate_schema,studio.validate_table,studio.get_table,studio.validate_record,studio.check_bindings)
                    c.commit()
                    return result
                import json
                a=create("inventory-dashboard")
                b=create("inventory-dashboard")
                self.assertNotEqual(a["table_id"],b["table_id"])
                for item in (a,b):
                    row=c.execute("SELECT draft,published FROM apps WHERE id=?",(item["id"],)).fetchone()
                    self.assertEqual(row["published"],0)
                    draft=json.loads(row["draft"])
                    studio.check_bindings(c,studio.validate_schema(draft),publishing=True)
                    table=studio.get_table(c,item["table_id"])
                    self.assertEqual(analytics.run(c,table,"live_metric",{"aggregation":"sum","value_column":"quantity"})["value"],190)
                purchase=create("purchase-request")
                draft=json.loads(c.execute("SELECT draft FROM apps WHERE id=?",(purchase["id"],)).fetchone()[0])
                self.assertIn("justification",business_rules.evaluate(draft["rules"],{"amount":50})["hidden"])
                self.assertNotIn("justification",business_rules.evaluate(draft["rules"],{"amount":1200})["hidden"])
                for key,expected in (("approval-routing","manual review"),("incident-routing","immediate review")):
                    w=create(key)
                    record=workflow_store.get(c,w["id"])
                    self.assertEqual(record["published"],0)
                    self.assertEqual(native_workflow.simulate(record["graph"],w["inputs"])["output"],{"route":expected})
                self.assertEqual(c.execute("SELECT count(*) FROM native_workflow_runs").fetchone()[0],0)
                self.assertEqual(c.execute("SELECT count(*) FROM automation_jobs").fetchone()[0],0)
            finally:c.close()
