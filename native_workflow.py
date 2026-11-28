"""Deterministic, bounded native workflow dry-run engine.

No database mutations, arbitrary code, network, credentials, clock, filesystem,
or persisted executions. Graphs are validated completely before evaluation.
"""
import hashlib
import json
import math
import re

FORMAT = "ngep-workflow-v1"
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
MAX_NODES = 40
MAX_FIELDS = 32
MAX_STATE = 64


def shape(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("Invalid workflow object properties")


def ident(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError("Invalid workflow identifier")
    return value


def scalar(value):
    if value is None or type(value) is bool:
        return value
    if isinstance(value, str) and len(value) <= 1000 and "\x00" not in value:
        try: value.encode("utf-8")
        except UnicodeEncodeError: raise ValueError("Workflow strings must be valid UTF-8") from None
        return value
    if type(value) in (int, float) and abs(value) <= 10**12 and math.isfinite(value):
        return value
    raise ValueError("Workflow values must be bounded JSON scalars")


def operand(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid workflow operand")
    if set(value) == {"literal"}:
        return {"literal": scalar(value["literal"])}
    if set(value) == {"field"}:
        return {"field": ident(value["field"])}
    raise ValueError("Operand must specify one literal or field")


def validate(graph):
    shape(graph, ("format", "name", "entry", "nodes"))
    if graph["format"] != FORMAT:
        raise ValueError("Unsupported workflow format")
    if not isinstance(graph["name"], str) or not graph["name"].strip() or len(graph["name"]) > 100:
        raise ValueError("Workflow name must be 1–100 characters")
    scalar(graph["name"])
    entry = ident(graph["entry"])
    nodes = graph["nodes"]
    if not isinstance(nodes, list) or not 2 <= len(nodes) <= MAX_NODES:
        raise ValueError("Workflow requires 2–40 nodes")
    index = {}
    edges = {}
    for raw in nodes:
        if not isinstance(raw, dict):
            raise ValueError("Invalid workflow node")
        key = ident(raw.get("id"))
        if key in index:
            raise ValueError("Duplicate workflow node ID")
        kind = raw.get("type")
        node = {"id": key, "type": kind}
        if kind == "start":
            shape(raw, ("id", "type", "next"))
            node["next"] = ident(raw["next"])
            edges[key] = [node["next"]]
        elif kind == "assign":
            shape(raw, ("id", "type", "key", "value", "next"))
            node.update(key=ident(raw["key"]), value=operand(raw["value"]), next=ident(raw["next"]))
            edges[key] = [node["next"]]
        elif kind == "branch":
            shape(raw, ("id", "type", "left", "op", "right", "yes", "no"))
            if raw["op"] not in ("eq", "ne", "gt", "gte", "lt", "lte"):
                raise ValueError("Unsupported workflow comparison")
            node.update(left=operand(raw["left"]), op=raw["op"], right=operand(raw["right"]),
                        yes=ident(raw["yes"]), no=ident(raw["no"]))
            edges[key] = [node["yes"], node["no"]]
        elif kind == "finish":
            shape(raw, ("id", "type", "output"))
            if not isinstance(raw["output"], list) or len(raw["output"]) > MAX_FIELDS:
                raise ValueError("Invalid workflow output selection")
            node["output"] = [ident(field) for field in raw["output"]]
            if len(set(node["output"])) != len(node["output"]):
                raise ValueError("Duplicate workflow output field")
            edges[key] = []
        else:
            raise ValueError("Unsupported workflow node type")
        index[key] = node
    if entry not in index or index[entry]["type"] != "start" or sum(n["type"] == "start" for n in index.values()) != 1:
        raise ValueError("Workflow requires exactly one start entry")
    if any(target not in index for targets in edges.values() for target in targets):
        raise ValueError("Workflow edge points to a missing node")
    active = set()
    visited = set()

    def visit(key):
        if key in active:
            raise ValueError("Workflow cycles are not supported")
        if key in visited:
            return
        active.add(key)
        for target in edges[key]:
            visit(target)
        active.remove(key)
        visited.add(key)

    visit(entry)
    if len(visited) != len(index):
        raise ValueError("Workflow contains unreachable nodes")
    return {"format": FORMAT, "name": graph["name"].strip(), "entry": entry,
            "nodes": [index[k] for k in sorted(index)]}


def simulate(graph, inputs):
    graph = validate(graph)
    if not isinstance(inputs, dict) or len(inputs) > MAX_FIELDS:
        raise ValueError("Provide at most 32 workflow input fields")
    state = {ident(k): scalar(v) for k, v in inputs.items()}
    canonical = json.dumps(graph, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    digest = hashlib.sha256(canonical.encode("ascii")).hexdigest()
    index = {n["id"]: n for n in graph["nodes"]}
    trace = []

    def read(value):
        if "literal" in value:
            return value["literal"]
        if value["field"] not in state:
            raise ValueError("Required workflow field is missing")
        return state[value["field"]]

    def compare(left, op, right):
        numbers = type(left) in (int, float) and type(right) in (int, float)
        if op in ("eq", "ne"):
            equal = (numbers or type(left) is type(right)) and left == right
            return equal if op == "eq" else not equal
        if not numbers:
            raise ValueError("Ordered comparisons require numeric operands")
        if op == "gt": return left > right
        if op == "gte": return left >= right
        if op == "lt": return left < right
        return left <= right

    key = graph["entry"]
    for _ in range(MAX_NODES):
        node = index[key]
        kind = node["type"]
        step = {"node": key, "type": kind}
        try:
            if kind == "finish":
                output = {k: read({"field": k}) for k in node["output"]}
                trace.append({**step, "outcome": "finished"})
                return {"status": "completed", "graph_sha256": digest, "trace": trace, "output": output, "side_effects": False}
            if kind == "branch":
                yes = compare(read(node["left"]), node["op"], read(node["right"]))
                target = node["yes"] if yes else node["no"]
                outcome = "yes" if yes else "no"
            else:
                if kind == "assign":
                    value = read(node["value"])
                    if node["key"] not in state and len(state) >= MAX_STATE:
                        raise ValueError("Workflow state exceeds limits")
                    state[node["key"]] = value
                target, outcome = node["next"], "continue"
            trace.append({**step, "outcome": outcome, "next": target})
            key = target
        except ValueError as exc:
            trace.append({**step, "outcome": "failed"})
            return {"status": "failed", "graph_sha256": digest, "trace": trace, "output": None,
                    "error": str(exc), "side_effects": False}
    raise ValueError("Workflow step limit exceeded")
