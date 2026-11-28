import unittest
from migration_analyzer import analyze, review_digest
from studio import validate_schema
PREFIX='<mvc:View xmlns:mvc="sap.ui.core.mvc" xmlns="sap.m">'
def view(content):return PREFIX+content+'</mvc:View>'
class MigrationAnalyzerTest(unittest.TestCase):
    def report(self,source):return analyze(source,"Converted fixture",validate_schema)
    def test_literal_view_and_stable_ids(self):
        src=view('<Page id="page1" title="Materials"><content><Title id="title1" text="Material entry"/><Label id="label1" text="Material" labelFor="material" required="true"/><Input id="material" placeholder="Enter name"/><Input id="qty" type="Number"/><Text id="note" text="Use synthetic data"/></content></Page>')
        result=self.report(src);self.assertIsNotNone(result["candidate"]);self.assertFalse(result["certified"])
        self.assertEqual(result,self.report(src))
        children=result["candidate"]["pages"][0]["children"]
        self.assertEqual([x["id"] for x in children],["title1","material","qty","note"])
        self.assertEqual(children[1]["label"],"Material");self.assertTrue(children[1]["required"])
        self.assertEqual(children[2]["type"],"number");self.assertFalse(result["candidate"]["workflow"])
        nodes=result["ui5_preview"]["pages"][0]["nodes"]
        self.assertEqual([n["kind"] for n in nodes],["Title","Label","Input","Input","Text"])
        self.assertEqual(nodes[1]["props"]["labelFor"],nodes[2]["id"])
        self.assertEqual(next(x for x in result["controls"] if x["source_id"]=="label1")["target_id"],"material")
    def test_blockers_and_unknown_format(self):
        result=self.report(view('<Page><Input id="name" value="{model>/secret}"/><Button id="submit" text="Save" press=".onSave"/><Input id="disabled" enabled="false"/></Page>'))
        self.assertIsNone(result["candidate"]);self.assertIsNone(result["ui5_preview"])
        self.assertTrue({"binding","unsupported_control","unsupported_property"}<=set(x["code"] for x in result["issues"]))
        self.assertNotIn("model>/secret",str(result))
        self.assertEqual(self.report('{"unknown":"Neptune package"}')["format"],"unsupported")
        self.assertIsNone(self.report(view('<Input id="x" value="initial"/>'))["candidate"])
        self.assertIsNone(self.report(view('<Input id="x"/><Input id="x"/>'))["candidate"])
        self.assertIsNone(self.report(view('<Label text="Missing" labelFor="nonexistent"/>'))["candidate"])
    def test_parser_limits_and_no_entities(self):
        for source in ('<!DOCTYPE View [<!ENTITY x SYSTEM "file:///etc/passwd">]>'+view('<Text text="&x;"/>'),view('<?external process?><Text text="x"/>'),view('<VBox>'*13+'<Text text="x"/>'+'</VBox>'*13),view('<Input/> '*161)):
            with self.subTest(source=source[:40]):
                result=self.report(source);self.assertIsNone(result["candidate"])
                self.assertTrue(any(x["severity"]=="blocker" for x in result["issues"]))
        with self.assertRaises(ValueError):self.report("x"*48001)

    def test_review_and_loss_blockers(self):
        source=view('<Page title="Fixture"><Label text="Name" labelFor="x"/><Input id="x"/></Page>')
        first=self.report(source)
        self.assertEqual(review_digest(first),review_digest(self.report(source)))
        self.assertNotEqual(review_digest(first),review_digest(analyze(source,"Different name",validate_schema)))
        for content,code in (
            ('<VBox><content><Text text="x"/></content></VBox>',"invalid_aggregation"),
            ('<Label text="Agreement" labelFor="check"/><CheckBox id="check" text="Accept"/>',"checkbox_label_loss"),
            ('<Text text="'+("😀"*1100)+'"/>',"schema_validation"),
        ):
            with self.subTest(code=code):
                r=self.report(view(content))
                self.assertIsNone(r["candidate"])
                self.assertIsNone(review_digest(r))
                self.assertIn(code,{i["code"] for i in r["issues"]})
