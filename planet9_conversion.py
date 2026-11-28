"""Independently implemented, intentionally narrow .planet9 literal converter.

The observed envelope is not a complete format specification. Unknown fields
and behavior fail closed. Reuse the existing static UI5 XML analyzer and never
execute imported scripts, instantiate vendor code or resolve model URLs.
"""
import hashlib
import re
import xml.etree.ElementTree as ET

import migration_analyzer
import planet9_inventory

CONTROLS = {
    "App": set(), "Page": {"title", "showNavButton"},
    "VBox": set(), "Title": {"text"}, "Text": {"text"},
    "Label": {"text"}, "Input": {"type", "placeholder", "required", "value"},
    "TextArea": {"placeholder", "required", "value"},
    "CheckBox": {"text", "required", "selected"},
    "DatePicker": {"value", "required"},
}
# Metadata does not confer permissions or configure the new application.
METADATA = {"id","ver","status","application","title","description","createdOn",
            "createdBy","package","ui5_theme"}
NEUTRAL_APP = {"disabled","enableStylesheet","enableObfuscate","generateVersionOnActivation",
               "enableFileStorage","useV2AppHandler","onlyRunLaunchpad","enableMultiDevelopment",
               "publicAccess","enableManifest","ui5_chart","ui5_f","ui5_table","ui5_tnt",
               "ui5_uxap","ui5_bootstrap","libHighchart","libHighmap","cus_theme","ui5_version",
               "ui5_url","manifest","printWidth","tabWidth","ui5_language","loadLaunchpadCode",
               "loadApplicationCode","componentInterface","roles","css","header"}
ROW_FIELDS = {"fieldNo","fieldParent","fieldName","fieldPos","fieldType","attributes",
              "request","response","script","customComponent","dataModel",*planet9_inventory.BINDINGS}
ATTR_FIELDS = {"attribute","grouping","value","script","translation","language"}
SAFE_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
STRUCTURE = {"App":{"Page"}, "Page":set(CONTROLS)-{"App","Page"}, "VBox":set(CONTROLS)-{"App","Page"}}


def convert(encoded, name, validate_schema):
    if not isinstance(name,str) or not name.strip() or len(name)>100:
        raise ValueError("Enter an application name of 1–100 characters")
    report = planet9_inventory.analyze(encoded)
    _, app = planet9_inventory.decode(encoded)
    report["format"] = "planet9-literal-app-v1"
    report["issues"] = [i for i in report["issues"] if i["code"] != "planet9_inventory_only"]
    issues = report["issues"]
    def block(code, message, path="/app"):
        if len(issues)<200:
            issues.append({"severity":"blocker","code":code,"message":message,"path":path})
    def warning(code,message,path="/app"):
        issues.append({"severity":"warning","code":code,"message":message,"path":path})
    def neutral(v):
        return v is None or v is False or v=="" or v==[]
    for key,value in app.items():
        if key=="objects" or key in METADATA:continue
        if key=="appType" and value=="A":continue
        if key=="ui5_m" and type(value) is bool:continue
        if key in ("compilerTarget","activationHistoryCount") and type(value) is int and value>=0:continue
        if key in NEUTRAL_APP and neutral(value):continue
        block("app_setting","Unsupported or active application configuration requires explicit mapping")
    rows=app["objects"]
    by_id={row["fieldNo"]:row for row in rows}
    if len(by_id)!=len(rows):
        return report
    children={}
    props={}
    xml_ids={}
    names=set()
    for i,row in enumerate(rows):
        path="/app/objects/"+str(i)
        key=row["fieldNo"]
        kind=row["fieldType"].removeprefix("sap.m.")
        if row["fieldType"]!="sap.m."+kind or kind not in CONTROLS:
            block("unsupported_control","Unsupported component requires a separate adapter",path)
            continue
        if set(row)-ROW_FIELDS:
            block("unknown_object_property","Unrecognized object metadata",path)
        if type(row.get("customComponent",False)) is not bool:
            block("object_flag","Invalid custom component flag",path)
        if not isinstance(row.get("script",""),str):
            block("script_shape","Unsupported script metadata",path)
        if any(not neutral(row.get(k)) for k in planet9_inventory.BINDINGS):
            block("binding_metadata","Binding metadata requires a model adapter",path)
        if row["fieldPos"]<0:
            block("position","Negative object position",path)
        child_group=children.setdefault(row["fieldParent"],[])
        child_group.append(row)
        # The source field name is the UI control identity in this restricted
        # subset. Unverified or conflicting names are not guessed.
        field_name=row["fieldName"]
        if not SAFE_NAME.fullmatch(field_name) or field_name in names:
            block("field_name","Unsupported or duplicate control name",path)
        names.add(field_name)
        xml_ids[key]=field_name
        attrs={}
        for item in row["attributes"]:
            if not isinstance(item,dict):
                block("attribute_shape","Unsupported attribute object",path);continue
            attr=item.get("attribute")
            if (set(item)-ATTR_FIELDS or item.get("grouping")!="Properties" or
                not isinstance(attr,str) or attr not in CONTROLS[kind] or attr in attrs or
                not isinstance(item.get("value"),str) or item.get("script","")!="" or
                item.get("translation",[])!=[] or item.get("language","") not in ("",None)):
                block("unsupported_attribute","Unsupported, duplicate, scripted or translated property",path);continue
            attrs[attr]=item["value"]
        props[key]=attrs
    roots=children.get(0,[])
    if len(roots)!=1 or roots[0]["fieldType"]!="sap.m.App" or any(type(p) is int and p!=0 for p in children):
        block("root_structure","Expected one App root and no auxiliary root objects")
    for parent,group in children.items():
        positions=[r["fieldPos"] for r in group]
        if len(positions)!=len(set(positions)):
            block("position_collision","Ambiguous sibling ordering")
        if type(parent) is int:continue
        if parent not in by_id:continue
        kind=by_id[parent]["fieldType"].removeprefix("sap.m.")
        if any(r["fieldType"].removeprefix("sap.m.") not in STRUCTURE.get(kind,set()) for r in group):
            block("unsupported_aggregation","Unsupported parent-child component relationship")
    if issues:
        return report
    # Iterative inventory above rejects cycles. Bound recursive reconstruction
    # independently before generating an inert XML string.
    def element(row,depth=1):
        if depth>10:raise ValueError("Neptune hierarchy exceeds conversion depth")
        key=row["fieldNo"]
        tag=row["fieldType"].removeprefix("sap.m.")
        node=ET.Element("{sap.m}"+tag,{"id":xml_ids[key],**props[key]})
        for child in sorted(children.get(key,[]),key=lambda c:c["fieldPos"]):
            node.append(element(child,depth+1))
        return node
    try:
        view=ET.Element("{sap.ui.core.mvc}View")
        view.append(element(roots[0]))
        xml=ET.tostring(view,encoding="unicode")
        converted=migration_analyzer.analyze(xml,name,validate_schema)
    except (ValueError,UnicodeError):
        block("conversion_limit","Source exceeds supported literal conversion limits")
        return report
    report["issues"].extend(converted["issues"])
    if converted["candidate"] is None:
        return report
    mapped={row["source_id"]:row for row in converted["controls"]}
    for row in rows:
        target=mapped.get(row["fieldName"])
        if target is None:
            block("unmapped_object","A source object has no conversion mapping")
            return report
    report["controls"]=[{**mapped[row["fieldName"]],"source_id":row["fieldNo"],
                         "source_name":row["fieldName"]} for row in rows]
    warning("metadata_review","Source app identity, theme, deployment and development metadata are not transferred; review native appearance and permissions.")
    report["candidate"]=converted["candidate"]
    report["ui5_preview"]=converted["ui5_preview"]
    return report
