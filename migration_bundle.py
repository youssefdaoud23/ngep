"""Bounded generic UI5 ZIP inventory and opt-in literal multi-view conversion.

Not a Neptune export decoder. No extraction, execution, or network requests.
"""
import base64
import copy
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


def analyze(encoded, validate_schema, *, convert_views=False, name=None):
    if type(convert_views) is not bool:raise ValueError("Invalid conversion mode")
    if convert_views and (not isinstance(name,str) or not name.strip() or len(name)>100):raise ValueError("Enter an application name of 1–100 characters")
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
    app_name=name
    views=[]
    blocked=False
    if convert_views:
        result["format"]="generic-ui5-literal-views-v1"
        issue("/", "bundle_approximation", "Independent literal views are ordered by source path; original routing, controllers and behavior are not certified.", "warning")
    else:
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
                if convert_views and category!="ui5_view":
                    blocked=True
                    issue(path,"unsupported_bundle_dependency","Every non-directory member must be a supported standalone .view.xml file; no dependency is discarded.")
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
                        view = migration_analyzer.analyze(source,(path.rsplit("/",1)[-1][:-len(".view.xml")][:100].strip() or "Imported view") if convert_views else "Imported view",validate_schema)
                    except (ValueError, UnicodeError):
                        blocked=True;issue(path,"view_limit_or_encoding","View exceeds analyzer limits or is not UTF-8");continue
                    row["control_count"] = len(view["controls"])
                    row["blocker_count"] = sum(i["severity"]=="blocker" for i in view["issues"])
                    if convert_views:
                        if view["candidate"] is None:blocked=True
                        else:views.append((path,view))
                    # Default inventory does not return source control IDs or candidate content.
                    for item in view["issues"]:
                        issue(path, item["code"], item["message"][:240], item["severity"])
                else:
                    issue(path,"dependency_review","File inventoried; contents and cross-file dependencies are not interpreted.", "warning")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, binascii.Error, zlib.error):
        raise ValueError("Invalid, damaged or unsupported ZIP archive") from None
    if convert_views and not blocked and views:
        try:
            candidate,preview,mappings=combine_views(views,app_name,validate_schema)
            result.update(candidate=candidate,ui5_preview=preview,controls=mappings)
        except ValueError:
            issue("/","bundle_schema_limit","Combined views exceed NGEP schema/preview limits or have invalid identifiers.")
    result["issue_limit_reached"] = len(result["issues"]) == MAX_ISSUES
    return result

def combine_views(views,name,validate_schema):
    """Prefix all local identities by source path; preserve merged-label mappings."""
    pages=[];preview_pages=[];mappings=[];preview_count=0
    def scoped(prefix,path,ident):
        return prefix+hashlib.sha256((path+"\0"+ident).encode("utf-8")).hexdigest()[:32]
    # UI5 frame contract requires 24 hex characters after legacy-.
    def preview_id(path,ident):return scoped("legacy-",path,ident)[:31]
    for path,view in views:
        schema=copy.deepcopy(view["candidate"])
        model=copy.deepcopy(view["ui5_preview"])
        ids={}
        def remap_native(node):
            old=node["id"]
            node["id"]=ids[old]=scoped("ui5_",path,old)
            for ch in node.get("children",[]):remap_native(ch)
        for page in schema["pages"]:remap_native(page);pages.append(page)
        for row in view["controls"]:
            mappings.append({**row,"source_file":path,"target_id":ids.get(row["target_id"],"")})
        # The original analyzer omits an inventory row for a synthetic root
        # page; provide its deterministic source-to-target mapping explicitly.
        for page in view["candidate"]["pages"]:
            if not any(row["target_id"]==page["id"] for row in view["controls"]):
                mappings.append({"source_file":path,"path":"/View","source_type":"sap.ui.core.mvc.View","source_id":"","target_type":"page","target_id":ids[page["id"]]})
        def remap_preview(node):
            nonlocal preview_count
            preview_count+=1
            node["id"]=preview_id(path,node["id"])
            if "labelFor" in node["props"]:node["props"]["labelFor"]=preview_id(path,node["props"]["labelFor"])
            for ch in node["children"]:remap_preview(ch)
        for page in model["pages"]:
            page["id"]=preview_id(path,page["id"])
            for n in page["nodes"]:remap_preview(n)
            preview_pages.append(page)
    if preview_count>160:raise ValueError("Combined preview limit")
    migration_analyzer.preview_limits({"pages":preview_pages})
    candidate=validate_schema({"name":name.strip(),"schema_version":2,"workflow":False,"pages":pages})
    return candidate,{"format":"ngep-ui5-preview-v1","pages":preview_pages},mappings
