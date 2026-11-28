import copy
import json
import tempfile
import unittest
from pathlib import Path

import database
import reusable_blocks as blocks
import studio
import workflow_store


def fixture():
    return {"name":"Block fixture","schema_version":2,"workflow":False,"pages":[
        {"id":"p","label":"Main","children":[
            {"id":"group","type":"section","label":"Contact","children":[
                {"id":"name","type":"text","label":"Full name","required":True},
                {"id":"email","type":"email","label":"Email","placeholder":"name@example.test"}]},
            {"id":"amount","type":"number","label":"Amount"}]}]}


class BlockTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"blocks.db"
        self.c=database.connect(self.path)
        self.addCleanup(self.c.close)
        blocks.initialize(self.c)
        self.c.commit()

    def test_versions_and_independent_copies(self):
        source=fixture()
        saved=blocks.create(self.c,"owner","Contact",source,"group",studio.validate_schema)
        self.c.commit()
        ident=saved["id"]
        first=blocks.instantiate(self.c,"owner",ident,1,studio.validate_schema)
        again=blocks.instantiate(self.c,"owner",ident,1,studio.validate_schema)
        self.assertEqual(first["count"],3)
        self.assertEqual(first["depth"],2)
        self.assertFalse({n["id"] for n in blocks.walk([first["node"]])}&{n["id"] for n in blocks.walk([again["node"]])})
        self.assertFalse({n["id"] for n in blocks.walk([first["node"]])}&{"group","name","email"})
        source["pages"][0]["children"][0]["label"]="Contact v2"
        self.assertEqual(blocks.new_version(self.c,"owner",ident,1,source,"group",studio.validate_schema)["latest"],2)
        self.c.commit()
        with self.assertRaises(workflow_store.Conflict):
            blocks.new_version(self.c,"owner",ident,1,source,"group",studio.validate_schema)
        self.c.rollback()
        self.assertEqual(blocks.instantiate(self.c,"owner",ident,1,studio.validate_schema)["node"]["label"],"Contact")
        self.assertEqual(blocks.instantiate(self.c,"owner",ident,2,studio.validate_schema)["node"]["label"],"Contact v2")
        self.assertEqual([v["version"] for v in blocks.history(self.c,"owner",ident)],[2,1])
        self.assertIsNone(blocks.history(self.c,"another",ident))
        self.assertEqual(blocks.list_blocks(self.c,"another"),[])
        self.assertIsNone(blocks.instantiate(self.c,"another",ident,1,studio.validate_schema))
        self.assertIsNone(blocks.new_version(self.c,"another",ident,2,source,"group",studio.validate_schema))
        self.c.rollback()
        self.c.close()
        self.c=database.connect(self.path)
        self.addCleanup(self.c.close)
        self.assertEqual(blocks.list_blocks(self.c,"owner")[0]["latest"],2)

    def test_dependencies_are_rejected_not_dropped(self):
        cases=[]
        f=fixture();f["data_binding"]={"table_id":"a"*24,"mapping":{"name":"name"}};cases.append(f)
        f=fixture();f["rules"]=[{"effect":"require_when","when":{"field":"amount","op":"gte","value":1000},"target":"name"}];cases.append(f)
        f=fixture();f["pages"][0]["children"].append({"id":"external","type":"api_result","label":"Lookup","operation_id":"a"*24,"parameter_bindings":{"q":"name"}});cases.append(f)
        for kind in ("data_table","live_metric","bar_chart","api_result","sap_result","action_button"):
            f=fixture();f["pages"][0]["children"][0]["children"].append({"id":"external","type":kind,"label":"External"});cases.append(f)
        f=fixture();f["pages"][0]["children"][0]["children"][0]["unknown"]="not portable";cases.append(f)
        for f in cases:
            with self.subTest(schema=f):
                with self.assertRaises(ValueError):blocks.extract(f,"group",studio.validate_schema)
        self.assertEqual(blocks.list_blocks(self.c,"owner"),[])

    def test_caps_and_exact_versions(self):
        saved=blocks.create(self.c,"owner","Contact",fixture(),"group",studio.validate_schema);self.c.commit()
        with self.assertRaises(ValueError):blocks.instantiate(self.c,"owner",saved["id"],True,studio.validate_schema)
        self.assertIsNone(blocks.instantiate(self.c,"owner",saved["id"],2,studio.validate_schema))
        with self.assertRaises(ValueError):blocks.extract(fixture(),"missing",studio.validate_schema)
        with self.assertRaises(ValueError):blocks.create(self.c,"owner"," ",fixture(),"group",studio.validate_schema)

