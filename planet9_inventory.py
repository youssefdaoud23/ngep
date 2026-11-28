"""Read-only inventory of the observed Base64 JSON Neptune app export envelope.

This is a format-specific inventory, not an execution or conversion adapter.
Only structural counts and known UI5 class names are returned.
"""
import base64
import binascii
import collections
import hashlib
import re

import request_json

MAX_SOURCE = 180 * 1024
MAX_OBJECTS = 500
UI5_CLASS = re.compile(r"sap\.(?:m|f|ui)\.[A-Za-z][A-Za-z0-9_.]{0,72}")
PARENT_ROOTS = (0, 99999)
BINDINGS = ("bindingParentID", "bindingSource", "bindingType", "bindingValue", "modelPath", "odataSource")


def decode(encoded):
    if not isinstance(encoded, str) or not encoded or len(encoded) > MAX_SOURCE:
        raise ValueError("Choose a Neptune export of at most 180 KiB")
    try:
        raw = encoded.encode("ascii")
        decoded = base64.b64decode(raw.strip(), validate=True)
    except (UnicodeError, ValueError, binascii.Error):
        raise ValueError("Unsupported Neptune export encoding; expected Base64 JSON") from None
    root = request_json.loads(decoded)
    if not isinstance(root, dict) or set(root) != {"app"} or not isinstance(root["app"], dict):
        raise ValueError("Unsupported Neptune export envelope; expected a single app object")
    app = root["app"]
    objects = app.get("objects")
    if not isinstance(app.get("application"), str) or not isinstance(objects, list) or not 1 <= len(objects) <= MAX_OBJECTS:
        raise ValueError("Unsupported Neptune application structure (1–500 objects)")
    return raw, app


def analyze(encoded):
    raw, app = decode(encoded)
    objects = app["objects"]
    ids = {}
    types = collections.Counter()
    stats = collections.Counter({k: 0 for k in (
        "objects", "attributes", "script_objects", "script_attributes",
        "binding_objects", "custom_components", "model_entries",
        "request_entries", "response_entries", "unknown_classes",
        "duplicate_ids", "missing_parents", "unknown_root_markers", "cyclic_objects",
        "root_objects", "unknown_attribute_shapes", "app_code_sections")})
    stats["objects"] = len(objects)

    def array(row, key, optional=False):
        value = row.get(key, [] if optional else None)
        if not isinstance(value, list):
            raise ValueError("Unsupported Neptune object collection")
        return value

    def string(value, max_length):
        return isinstance(value, str) and 0 < len(value) <= max_length

    for row in objects:
        if not isinstance(row, dict):
            raise ValueError("Unsupported Neptune object")
        key, parent, kind = row.get("fieldNo"), row.get("fieldParent"), row.get("fieldType")
        if not string(key, 100) or not string(kind, 100) or not string(row.get("fieldName"), 200):
            raise ValueError("Invalid Neptune object identity")
        if not (type(parent) is int or string(parent, 100)) or type(row.get("fieldPos")) is not int:
            raise ValueError("Invalid Neptune object hierarchy")
        if key in ids:
            stats["duplicate_ids"] += 1
        else:
            ids[key] = parent
        if UI5_CLASS.fullmatch(kind):
            types[kind] += 1
        else:
            stats["unknown_classes"] += 1
        if row.get("customComponent") is True:
            stats["custom_components"] += 1
        if row.get("script"):
            stats["script_objects"] += 1
        if any(row.get(k) for k in BINDINGS):
            stats["binding_objects"] += 1
        attrs = array(row, "attributes")
        stats["attributes"] += len(attrs)
        for attribute in attrs:
            if not isinstance(attribute, dict):
                stats["unknown_attribute_shapes"] += 1
            elif attribute.get("script"):
                stats["script_attributes"] += 1
        for key, metric in (("request", "request_entries"), ("response", "response_entries"), ("dataModel", "model_entries")):
            stats[metric] += len(array(row, key, optional=True))

    # The two observed exports use integer root markers 0/99999 and string
    # object IDs for other parents. Unknown markers remain explicit blockers.
    for parent in ids.values():
        if type(parent) is int:
            stats["root_objects"] += 1
            if parent not in PARENT_ROOTS:
                stats["unknown_root_markers"] += 1
        elif parent not in ids:
            stats["missing_parents"] += 1
    cyclic = set()
    done = set()
    for start in ids:
        path = {}
        key = start
        while isinstance(key, str) and key in ids and key not in done:
            if key in path:
                cyclic.update(k for k, pos in path.items() if pos >= path[key])
                break
            path[key] = len(path)
            key = ids[key]
        done.update(path)
    stats["cyclic_objects"] = len(cyclic)
    stats["app_code_sections"] = sum(bool(app.get(k)) for k in ("css", "header", "manifest"))
    issues = [{"severity": "blocker", "path": "/", "code": "planet9_inventory_only",
               "message": "Observed Neptune application envelope recognized. Native conversion, scripts, models and runtime equivalence are not supported yet."}]
    for metric, message in (
        ("duplicate_ids", "Duplicate object identifiers"),
        ("missing_parents", "Unresolved parent references"),
        ("unknown_root_markers", "Unrecognized integer parent markers"),
        ("cyclic_objects", "Objects participating in hierarchy cycles"),
        ("unknown_attribute_shapes", "Unknown attribute shapes"),
        ("unknown_classes", "Nonstandard or unrecognized component classes"),
        ("custom_components", "Custom components"),
        ("script_objects", "Objects with script content"),
        ("script_attributes", "Attributes with script content"),
        ("binding_objects", "Objects with binding metadata"),
        ("model_entries", "Data model entries"),
        ("request_entries", "Request mappings"),
        ("response_entries", "Response mappings"),
        ("app_code_sections", "Application CSS/header/manifest sections"),
    ):
        if stats[metric]:
            issues.append({"severity": "blocker", "path": "/app/objects", "code": metric,
                           "message": message + ": " + str(stats[metric])})
    return {"format": "planet9-base64-app-inventory-v1",
            "source_sha256": hashlib.sha256(raw).hexdigest(), "candidate": None,
            "ui5_preview": None, "certified": False, "controls": [], "issues": issues,
            "planet9_inventory": {"metrics": dict(stats), "ui5_classes": dict(sorted(types.items()))}}
