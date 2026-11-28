import copy
import unittest

from planet9_conversion import convert
from migration_analyzer import review_digest
from studio import validate_schema
from test_planet9_inventory import encode


def fixture():
    def node(key,parent,pos,kind,name,**properties):
        return {"fieldNo":key,"fieldParent":parent,"fieldPos":pos,
                "fieldType":"sap.m."+kind,"fieldName":name,"script":"",
                "customComponent":False,"request":[],"response":[],
                "attributes":[{"attribute":k,"grouping":"Properties","value":v,
                               "script":"","translation":[]} for k,v in properties.items()]}
    return {"app":{"application":"synthetic","appType":"A","objects":[
        node("four","page",3,"Input","Quantity",type="Number",placeholder="Quantity"),
        node("one",0,1,"App","App"),
        node("five","three",1,"Text","Detail",text="Nested fixture"),
        node("page","one",1,"Page","Page",title="Order entry"),
        node("three","page",2,"VBox","Group"),
        node("two","page",1,"Title","Heading",text="Order fixture"),
    ]}}


def report(value,name="Native fixture"):
    return convert(encode(value),name,validate_schema)


class Planet9ConversionTest(unittest.TestCase):
    def test_literal_conversion_order_and_identity(self):
        f=fixture()
        r=report(f)
        self.assertIsNotNone(r["candidate"],r["issues"])
        self.assertFalse(r["certified"])
        page=r["candidate"]["pages"][0]
        self.assertEqual(page["label"],"Order entry")
        self.assertEqual([n["id"] for n in page["children"]],["Heading","Group","Quantity"])
        self.assertEqual(page["children"][1]["children"][0]["content"],"Nested fixture")
        self.assertEqual(page["children"][2]["type"],"number")
        self.assertEqual(page["children"][2]["placeholder"],"Quantity")
        self.assertEqual(len(r["controls"]),6)
        self.assertEqual({c["source_id"]:c["source_name"] for c in r["controls"]}["four"],"Quantity")
        self.assertEqual(review_digest(r),review_digest(report(f)))
        self.assertNotEqual(review_digest(r),review_digest(report(f,"Different name")))
        self.assertFalse(r["candidate"]["workflow"])

    def test_unsafe_and_lossy_dependencies_block(self):
        mutations=[
            lambda f:f["app"].update(publicAccess=True),
            lambda f:f["app"].update(unknownSetting=False),
            lambda f:f["app"]["objects"][0].update(script="example script"),
            lambda f:f["app"]["objects"][0].update(bindingSource="model"),
            lambda f:f["app"]["objects"][0].update(customComponent=True),
            lambda f:f["app"]["objects"][0].update(fieldType="sap.m.Button"),
            lambda f:f["app"]["objects"][0].update(fieldParent=99999),
            lambda f:f["app"]["objects"][0].update(fieldPos=1),
            lambda f:f["app"]["objects"][0].update(fieldName="Heading"),
            lambda f:f["app"]["objects"][0]["attributes"][0].update(value="{model>/qty}"),
            lambda f:f["app"]["objects"][0]["attributes"][0].update(grouping="Events"),
            lambda f:f["app"]["objects"][0]["attributes"][0].update(translation=[{"text":"x"}]),
            lambda f:f["app"]["objects"][0]["attributes"].append({"attribute":"unknown","grouping":"Properties","value":"x"}),
            lambda f:f["app"]["objects"][0].update(fieldParent="four"),
        ]
        for mutate in mutations:
            f=copy.deepcopy(fixture());mutate(f)
            r=report(f)
            self.assertIsNone(r["candidate"],r["issues"])
            self.assertTrue(any(i["severity"]=="blocker" for i in r["issues"]))
            self.assertIsNone(review_digest(r))

    def test_no_implicit_conversion(self):
        from planet9_inventory import analyze
        r=analyze(encode(fixture()))
        self.assertIsNone(r["candidate"])
        self.assertEqual(r["format"],"planet9-base64-app-inventory-v1")
