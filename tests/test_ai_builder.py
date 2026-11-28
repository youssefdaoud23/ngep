import json, unittest
from unittest.mock import patch
import ai_builder
from studio import validate_schema

class AIAdapterTests(unittest.TestCase):
    def test_cloud_request_and_proposal(self):
        p={"kind":"cloud","origin":"https://example.com","model":"fixture","token":"fixture-secret"}
        proposal={"name":"Requests","pages":[{"label":"Details","children":[{"type":"email","label":"Email","required":True}]}]}
        response={"ok":True,"status":200,"data":{"choices":[{"finish_reason":"stop","message":{"content":json.dumps(proposal)}}]}}
        with patch("api_designer.execute",return_value=response) as call:
            schema=ai_builder.generate(p,"Create an email request form",validate_schema)
            op,body,origins,tokens=call.call_args.args
            self.assertEqual(op["path"],"/v1/chat/completions")
            self.assertEqual(body["response_format"],{"type":"json_object"})
            self.assertEqual(tokens,{"ai":"fixture-secret"})
            self.assertNotIn("fixture-secret",json.dumps(body))
            self.assertFalse(schema["workflow"])
            self.assertEqual(schema["pages"][0]["children"][0]["type"],"email")

    def test_native_provider_contracts(self):
        proposal={"name":"Requests","pages":[{"label":"Details","children":[{"type":"text","label":"Name"}]}]}
        content=json.dumps(proposal)
        fixtures=[
            ("anthropic","/v1/messages",{"stop_reason":"end_turn","content":[{"type":"text","text":content}]}),
            ("openai-responses","/v1/responses",{"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":content}]}]}),
            ("gemini","/v1beta/openai/chat/completions",{"choices":[{"finish_reason":"stop","message":{"content":content}}]})
        ]
        for kind,path,body in fixtures:
            with self.subTest(kind=kind):
                provider=ai_builder.validate_provider(kind,{"kind":kind,"model":"fixture","token":"fixture-secret"})
                with patch("api_designer.execute",return_value={"ok":True,"data":body}) as call:
                    self.assertEqual(ai_builder.generate(provider,"Generate a request form",validate_schema)["name"],"Requests")
                    op,payload,origins,tokens=call.call_args.args
                    self.assertEqual(op["path"],path)
                    if kind=="anthropic": self.assertEqual(call.call_args.kwargs["internal_headers"]["x-api-key"],"fixture-secret")
                    if kind=="openai-responses": self.assertFalse(payload["store"])
                    self.assertNotIn("fixture-secret",json.dumps(payload))
    def test_catalog_validation(self):
        for bad in ({"kind":"anthropic","model":"x","token":"key","origin":"https://evil.example"},{"kind":"openai","model":"x"},{"kind":"compatible","origin":"https://example.com","model":"x","path":"//evil/chat/completions"}):
            with self.assertRaises(ValueError):ai_builder.validate_provider("fixture",bad)

    def test_reject_external_actions_and_bad_components(self):
        for f in ({"type":"api_result","label":"API"},{"type":"text","label":"Input","onclick":"malicious"},{"type":"select","label":"Choice","options":["A","A"]}):
            with self.subTest(f=f),self.assertRaises(ValueError):
                ai_builder.normalize({"name":"Test","pages":[{"label":"Page","children":[f]}]},validate_schema)

    def test_unique_table_mapping(self):
        fields=[{"id":str(i),"type":"text","label":label,"required":False} for i,label in enumerate(["123","É","Name","Name","name_2"])]
        cols,mapping=ai_builder.table_plan({},fields)
        self.assertEqual(len(set(mapping.values())),len(fields))
        self.assertEqual([c["key"] for c in cols],["field_123","field_","name","name_2","name_2_2"])
