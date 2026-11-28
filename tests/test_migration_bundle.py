import base64
import io
import stat
import unittest
import warnings
import zipfile
from migration_bundle import analyze, MAX_ARCHIVE, MAX_TOTAL, MAX_FILE, MAX_ENTRIES
from studio import validate_schema

VIEW = '<mvc:View xmlns:mvc="sap.ui.core.mvc" xmlns="sap.m"><Input id="field"/></mvc:View>'

def bundle(entries):
    buf = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in entries:
                z.writestr(name,data)
    return base64.b64encode(buf.getvalue()).decode("ascii")

class BundleTest(unittest.TestCase):
    def report(self, entries):
        return analyze(bundle(entries),validate_schema)

    def test_inventory_no_source_or_candidate(self):
        entries = [("view/Main.view.xml",VIEW),("controller/Main.controller.js",'fetch("private.example"); const m = new JSONModel(); this.getRouter().navTo("x");'),
                   ("manifest.json",'{"sap.app":{"dataSources":{"service":{"uri":"secret-url"}}},"sap.ui5":{"models":{"m":{}},"dependencies":{"libs":{"sap.m":{}}},"routing":{"routes":[{}]}}}'),
                   ("i18n/i18n.properties","name=private-secret"),("css/style.css","body{}")]
        encoded=bundle(entries);r=analyze(encoded,validate_schema)
        self.assertEqual(r,analyze(encoded,validate_schema))
        self.assertEqual(len(r["files"]),5)
        rows={f["kind"]:f for f in r["files"]}
        self.assertEqual(rows["ui5_view"]["control_count"],1)
        self.assertEqual(rows["controller"]["hints"]["network"],1)
        self.assertEqual(rows["manifest"]["hints"],{"models":1,"data_sources":1,"libraries":1,"routes":1})
        for secret in ["private-secret","private.example","secret-url",VIEW]:
            self.assertNotIn(secret,str(r))
        self.assertIsNone(r["candidate"]);self.assertIsNone(r["ui5_preview"]);self.assertFalse(r["certified"])

    def test_path_limits_and_duplicates(self):
        for path in ("../escape.js","/absolute.js","C:/file.js","a\\b.js","a/./b.js","a//b.js","a/"*13+"b.js"):
            with self.subTest(path=path),self.assertRaises(ValueError):
                self.report([(path,"x")])
        for entries in ([("A.js","a"),("a.js","b")],[("a.js","a"),("a.js","b")],[(str(i)+".js","x") for i in range(MAX_ENTRIES+1)]):
            with self.assertRaises(ValueError):self.report(entries)

    def test_expansion_limits_and_special_files(self):
        with self.assertRaises(ValueError):self.report([("huge.js","x"*(MAX_FILE+1))])
        with self.assertRaises(ValueError):self.report([(str(i)+".js","x"*MAX_FILE) for i in range(MAX_TOTAL//MAX_FILE+1)])
        link=zipfile.ZipInfo("link.js");link.create_system=3;link.external_attr=(stat.S_IFLNK|0o777)<<16
        with self.assertRaises(ValueError):self.report([(link,"/etc/passwd")])
        with self.assertRaises(ValueError):analyze(base64.b64encode(b"x"*(MAX_ARCHIVE+1)).decode(),validate_schema)
        with self.assertRaises(ValueError):analyze("not-base64",validate_schema)
        with self.assertRaises(ValueError):analyze(base64.b64encode(b"PK\x03\x04invalid").decode(),validate_schema)

    def test_unsupported_xml_and_script_are_blockers(self):
        r=self.report([("Main.view.xml",VIEW.replace('id="field"','value="{model>/secret}"')),("a.js","throw new Error('never run')"),("manifest.json","{broken")])
        self.assertTrue({"binding","script_review","manifest_invalid"}<={i["code"] for i in r["issues"]})
        self.assertIsNone(r["candidate"])
        self.assertNotIn("model>/secret",str(r))

    def test_damaged_member_rejected(self):
        raw=bytearray(base64.b64decode(bundle([("x.js","x"*200)])))
        raw[35]^=255
        with self.assertRaises(ValueError):analyze(base64.b64encode(raw).decode(),validate_schema)

    def test_multiview_conversion(self):
        files=[("B.view.xml",VIEW),("A.view.xml",VIEW)]
        r=analyze(bundle(files),validate_schema,convert_views=True,name="Combined")
        self.assertIsNotNone(r["candidate"])
        pages=r["candidate"]["pages"]
        self.assertEqual(len(pages),2)
        self.assertEqual(len({p["id"] for p in pages}|{p["children"][0]["id"] for p in pages}),4)
        self.assertFalse(r["candidate"]["workflow"])
        self.assertFalse(r["certified"])
        self.assertEqual(r["candidate"],analyze(bundle(list(reversed(files))),validate_schema,convert_views=True,name="Combined")["candidate"])
        self.assertIsNone(analyze(bundle(files),validate_schema)["candidate"])

    def test_multiview_blocks_dependencies_and_global_limits(self):
        for name in ("manifest.json","controller.js","style.css","part.fragment.xml"):
            r=analyze(bundle([("A.view.xml",VIEW),(name,"fixture")]),validate_schema,convert_views=True,name="Combined")
            self.assertIsNone(r["candidate"])
            self.assertIn("unsupported_bundle_dependency",{i["code"] for i in r["issues"]})
        r=analyze(bundle([(str(i)+".view.xml",VIEW) for i in range(21)]),validate_schema,convert_views=True,name="Combined")
        self.assertIsNone(r["candidate"])
        self.assertIn("bundle_schema_limit",{i["code"] for i in r["issues"]})
