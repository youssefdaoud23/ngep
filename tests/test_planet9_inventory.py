import base64
import copy
import json
import unittest
from planet9_inventory import analyze, MAX_OBJECTS


def fixture():
    def node(no, parent, kind):
        return dict(fieldNo=no, fieldParent=parent, fieldName="synthetic-field",
                    fieldPos=0, fieldType=kind, attributes=[], request=[], response=[],
                    script="", customComponent=False)
    return {"app": {"application": "synthetic-app", "css": "not returned",
        "objects": [node("root", 0, "sap.m.App"), node("field", "root", "sap.m.Input"),
                    node("model", 99999, "synthetic-custom")]}}


def encode(value):
    return base64.b64encode(json.dumps(value).encode()).decode()


class Planet9Test(unittest.TestCase):
    def test_inventory_and_minimization(self):
        f = fixture()
        row = f["app"]["objects"][1]
        row.update(script="example-code", bindingSource="example-model", dataModel=[{"value":"example-data"}])
        row["attributes"].append({"attribute":"value","value":"example-text","script":"example-event"})
        r = analyze(encode(f))
        self.assertEqual(r, analyze(encode(f)))
        self.assertEqual(r["format"], "planet9-base64-app-inventory-v1")
        m = r["planet9_inventory"]["metrics"]
        for key, count in {"objects":3,"attributes":1,"script_objects":1,"script_attributes":1,
                           "binding_objects":1,"unknown_classes":1,"model_entries":1,"root_objects":2}.items():
            self.assertEqual(m[key], count)
        self.assertEqual(r["planet9_inventory"]["ui5_classes"], {"sap.m.App":1,"sap.m.Input":1})
        self.assertFalse(r["certified"])
        self.assertIsNone(r["candidate"])
        self.assertNotIn("example-", json.dumps(r))
        self.assertNotIn("synthetic-app", json.dumps(r))
        self.assertNotIn("synthetic-field", json.dumps(r))

    def test_hierarchy_diagnostics(self):
        f = fixture()
        rows = f["app"]["objects"]
        rows[0]["fieldParent"] = "field"
        rows[2]["fieldParent"] = "missing"
        extra = copy.deepcopy(rows[2])
        extra.update(fieldNo="unknown",fieldParent=123)
        rows.extend([extra, copy.deepcopy(rows[0])])
        m = analyze(encode(f))["planet9_inventory"]["metrics"]
        for key, count in {"cyclic_objects":2,"missing_parents":1,"duplicate_ids":1,"unknown_root_markers":1}.items():
            self.assertEqual(m[key], count)

    def test_reject_unknown_envelopes_and_bounds(self):
        for raw in ("not base64", "", encode({"app":[]}), encode({"app":{"application":"x","objects":[]}}),
                    encode({"other":{}}), base64.b64encode(b'{"app":{},"app":{}}').decode()):
            with self.assertRaises(ValueError):
                analyze(raw)
        for mutation in (
            lambda rows: rows[0].update(fieldParent=True),
            lambda rows: rows[0].update(attributes={}),
            lambda rows: rows[0].update(fieldNo=""),
            lambda rows: rows.extend([copy.deepcopy(rows[0])]*MAX_OBJECTS),
        ):
            f = fixture()
            mutation(f["app"]["objects"])
            with self.assertRaises(ValueError): analyze(encode(f))
