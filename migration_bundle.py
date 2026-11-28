"""Bounded, read-only inventory of generic UI5 ZIP source bundles.

This is deliberately not a Neptune export format decoder. No extraction,
execution, network requests, persistence, or candidate creation.
"""
import base64
import binascii
import hashlib
import io
import json
import re
import stat
import zipfile
import zlib

import migration_analyzer

MAX_ARCHIVE = 180 * 1024  # base64 fits existing 256 KiB JSON request limit
MAX_TOTAL = 512 * 1024
MAX_FILE = 128 * 1024
MAX_ENTRIES = 64
MAX_ISSUES = 200
PATH_PART = re.compile(r"[^/\\:\x00-\x1f\x7f]{1,100}")
HINTS = {
    "models": r"\b(?:JSONModel|ODataModel|ResourceModel|setModel|getModel)\b",
    "network": r"\b(?:fetch|XMLHttpRequest|ajax|callFunction|submitChanges)\s*\(",
    "navigation": r"\b(?:navTo|toPage|navigateTo|getRouter)\s*\(",
    "neptune_helpers": r"\b(?:neptune|AppCache|sap\.neptune)\b",
}


def kind(path):
    lower = path.lower()
    if lower.endswith(".view.xml"): return "ui5_view"
    if lower.endswith(".fragment.xml"): return "ui5_fragment"
    if lower.endswith(".controller.js"): return "controller"
    if lower.endswith(".js") or lower.endswith(".ts"): return "script"
    if lower.rsplit("/", 1)[-1] == "manifest.json": return "manifest"
    if lower.endswith(".json"): return "json"
    if lower.endswith(".properties"): return "translations"
    if lower.endswith(".css"): return "stylesheet"
    if lower.endswith(".xml"): return "xml"
    return "other"


def analyze(encoded, validate_schema):
    if not isinstance(encoded, str) or not encoded or len(encoded) > ((MAX_ARCHIVE + 2) // 3) * 4:
        raise ValueError("Choose a ZIP archive of at most 180 KiB")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid base64 ZIP archive") from None
    if not raw or len(raw) > MAX_ARCHIVE or not raw.startswith(b"PK\x03\x04"):
        raise ValueError("Expected a nonempty standard ZIP archive of at most 180 KiB")
    result = {"format":"generic-ui5-zip-inventory-v1", "source_sha256":hashlib.sha256(raw).hexdigest(),
              "files":[], "controls":[], "issues":[], "candidate":None, "ui5_preview":None, "certified":False}
    def issue(path, code, message, severity="blocker"):
        if len(result["issues"]) < MAX_ISSUES:
            result["issues"].append({"path":path, "code":code, "message":message, "severity":severity})
    issue("/", "bundle_review_only", "ZIP inventory is read-only. Neptune edition-specific package support and cross-file behavior are not verified.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if not entries or len(entries) > MAX_ENTRIES:
                raise ValueError("ZIP exceeds entry limit (64)")
            seen = set()
            files = []
            total = 0
            for info in entries:
                # orig_filename retains embedded NULs which ZipInfo.filename truncates.
                name = info.orig_filename
                path = name[:-1] if name.endswith("/") else name
                parts = path.split("/")
                if len(path) > 240 or len(parts) > 12 or not all(PATH_PART.fullmatch(p) and p not in (".","..") for p in parts):
                    raise ValueError("ZIP contains an unsafe or unsupported path")
                folded = path.casefold()
                if folded in seen:
                    raise ValueError("ZIP contains duplicate or case-colliding paths")
                seen.add(folded)
                mode = stat.S_IFMT(info.external_attr >> 16)
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or (mode == stat.S_IFDIR and not info.is_dir()) or (mode == stat.S_IFREG and info.is_dir()):
                    raise ValueError("ZIP contains a link or special file")
                if info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError("Encrypted or unsupported ZIP compression")
                if info.file_size > MAX_FILE or info.file_size < 0:
                    raise ValueError("ZIP member exceeds 128 KiB")
                total += info.file_size
                if total > MAX_TOTAL:
                    raise ValueError("ZIP expanded contents exceed 512 KiB")
                if info.is_dir():
                    if info.file_size: raise ValueError("ZIP directory contains data")
                else:
                    files.append((path, info))
            if not files:
                raise ValueError("ZIP contains no source files")
            for path, info in sorted(files, key=lambda item:item[0]):
                # Check actual bytes and CRC; never write to disk or recursively unpack.
                with archive.open(info) as member:
                    data = member.read(MAX_FILE + 1)
                    if len(data) != info.file_size or len(data) > MAX_FILE or member.read(1):
                        raise ValueError("ZIP member length mismatch")
                category = kind(path)
                row = {"path":path, "kind":category, "size":len(data), "sha256":hashlib.sha256(data).hexdigest(), "hints":{}}
                result["files"].append(row)
                if category in ("controller","script"):
                    try: source = data.decode("utf-8-sig")
                    except UnicodeDecodeError:
                        issue(path,"source_encoding","Script is not valid UTF-8");continue
                    row["hints"] = {k:len(re.findall(pattern,source,re.I)) for k,pattern in HINTS.items()}
                    issue(path,"script_review","Script requires isolated behavior review; lexical hints are not a JavaScript parser.")
                elif category == "manifest":
                    try:
                        manifest = json.loads(data.decode("utf-8-sig"))
                        if not isinstance(manifest, dict): raise ValueError("Expected object")
                    except (ValueError, UnicodeError, RecursionError):
                        issue(path,"manifest_invalid","Manifest is not a valid UTF-8 JSON object");continue
                    def obj(value): return value if isinstance(value, dict) else {}
                    sap_app = obj(manifest.get("sap.app"))
                    sap_ui5 = obj(manifest.get("sap.ui5"))
                    routing = obj(sap_ui5.get("routing"))
                    routes = routing.get("routes")
                    row["hints"] = {"data_sources":len(obj(sap_app.get("dataSources"))),
                                    "models":len(obj(sap_ui5.get("models"))),
                                    "libraries":len(obj(obj(sap_ui5.get("dependencies")).get("libs"))),
                                    "routes":len(routes) if isinstance(routes,(list,dict)) else 0}
                    issue(path,"manifest_review","Manifest declarations counted only; destinations, models and navigation require explicit mapping.")
                elif category == "ui5_view":
                    try:
                        source = data.decode("utf-8-sig")
                        view = migration_analyzer.analyze(source,"Imported view",validate_schema)
                    except (ValueError, UnicodeError):
                        issue(path,"view_limit_or_encoding","View exceeds analyzer limits or is not UTF-8");continue
                    row["control_count"] = len(view["controls"])
                    row["blocker_count"] = sum(i["severity"]=="blocker" for i in view["issues"])
                    # Do not return candidate content, raw properties, or cross-file control IDs.
                    for item in view["issues"]:
                        issue(path, item["code"], item["message"][:240], item["severity"])
                else:
                    issue(path,"dependency_review","File inventoried; contents and cross-file dependencies are not interpreted.", "warning")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, binascii.Error, zlib.error):
        raise ValueError("Invalid, damaged or unsupported ZIP archive") from None
    result["issue_limit_reached"] = len(result["issues"]) == MAX_ISSUES
    return result
