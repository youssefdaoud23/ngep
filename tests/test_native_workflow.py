import copy
import unittest
from native_workflow import simulate, validate, FORMAT


def fixture():
    return {"format": FORMAT, "name": "Approval routing", "entry": "start", "nodes": [
        {"id": "start", "type": "start", "next": "review"},
        {"id": "review", "type": "branch", "left": {"field": "amount"}, "op": "gte",
         "right": {"literal": 1000}, "yes": "manual", "no": "automatic"},
        {"id": "manual", "type": "assign", "key": "route", "value": {"literal": "manual review"}, "next": "finish"},
        {"id": "automatic", "type": "assign", "key": "route", "value": {"literal": "automatic"}, "next": "finish"},
        {"id": "finish", "type": "finish", "output": ["route"]},
    ]}


class NativeWorkflowTest(unittest.TestCase):
    def test_both_branches_and_determinism(self):
        graph = fixture()
        before = copy.deepcopy(graph)
        for amount, expected, selected in [(999, "automatic", "no"), (1000, "manual review", "yes")]:
            r = simulate(graph, {"amount": amount})
            self.assertEqual(r["status"], "completed")
            self.assertEqual(r["output"], {"route": expected})
            self.assertFalse(r["side_effects"])
            self.assertEqual(r["trace"][1]["outcome"], selected)
            self.assertEqual(len(r["trace"]), 4)
            self.assertEqual(r, simulate(graph, {"amount": amount}))
        self.assertEqual(before, graph)
        reversed_graph = {**graph, "nodes": list(reversed(graph["nodes"]))}
        self.assertEqual(simulate(graph, {"amount": 1}), simulate(reversed_graph, {"amount": 1}))

    def test_reject_graphs_even_if_bad_branch_would_not_run(self):
        for mutation in (
            lambda g: g["nodes"][1].update(no="missing"),
            lambda g: g["nodes"][3].update(next="review"),
            lambda g: g["nodes"].append({"id": "orphan", "type": "finish", "output": []}),
            lambda g: g["nodes"].append(copy.deepcopy(g["nodes"][0])),
            lambda g: g["nodes"][3].update(type="http"),
            lambda g: g["nodes"][3].update(url="https://example.invalid"),
            lambda g: g["nodes"][3].update(value={"literal": {"nested": 1}}),
            lambda g: g["nodes"][3].update(value={"literal": float("nan")}),
            lambda g: g["nodes"][4].update(output=["route", "route"]),
            lambda g: g.update(entry="manual"),
        ):
            g = fixture()
            mutation(g)
            with self.subTest(graph=g), self.assertRaises(ValueError):
                validate(g)

    def test_runtime_failures_are_explicit_and_inert(self):
        for inputs in ({}, {"amount": True}, {"amount": "1200"}):
            r = simulate(fixture(), inputs)
            self.assertEqual(r["status"], "failed")
            self.assertEqual(r["trace"][-1]["node"], "review")
            self.assertIsNone(r["output"])
            self.assertFalse(r["side_effects"])
        g = fixture()
        g["nodes"][4]["output"] = ["missing"]
        self.assertEqual(simulate(g, {"amount": 1})["trace"][-1]["node"], "finish")

    def test_typed_equality_and_explicit_output(self):
        g = fixture()
        g["nodes"][1].update(op="eq", right={"literal": 1})
        self.assertEqual(simulate(g, {"amount": True})["output"], {"route": "automatic"})
        self.assertEqual(simulate(g, {"amount": 1.0})["output"], {"route": "manual review"})
        g["nodes"][2]["value"] = {"field": "amount"}
        self.assertEqual(simulate(g, {"amount": 1, "private": "not returned"})["output"], {"route": 1})
        for inputs in ({"amount": 10**13}, {"amount": {}}, {"amount": float("inf")}, {"__proto__": 1}, {"x": "x"*1001}):
            with self.assertRaises(ValueError):
                simulate(g, inputs)
