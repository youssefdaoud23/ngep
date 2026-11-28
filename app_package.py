"""Deterministic, data-free app bundles. External integrations never carried or activated."""
import copy,hashlib,json,re,secrets
FORMAT="ngep-app-package-v1"
MAX_BYTES=180000
def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def hash_content(content):return hashlib.sha256(encoded(content)).hexdigest()
def references(schema,nodes):
    refs=set()
    if schema.get("data_binding"):refs.add(schema["data_binding"]["table_id"])
    for n in nodes(schema):
        if n["type"] in ("data_table","live_metric","bar_chart") and n.get("table_id"):refs.add(n["table_id"])
    return refs
def redact(schema,nodes):
    schema=copy.deepcopy(schema);requirements=[]
    if schema.get("workflow"):requirements.append({"kind":"workflow"})
    schema["workflow"]=False;schema.pop("workflow_target",None)
    if "rules" in schema:schema["rules"]=[r for r in schema["rules"] if r["effect"]!="workflow_when"]
    for n in nodes(schema):
        n.pop("visible_columns",None)
        if n["type"]=="api_result":
            requirements.append({"kind":"api","node_id":n["id"]})
            n.update(operation_id="",data_path="");n.pop("parameter_bindings",None)
        elif n["type"]=="sap_result":
            requirements.append({"kind":"sap","node_id":n["id"]})
            n.update(service="",entity="")
    return schema,requirements
def export(c,schema,get_table,nodes,validate_schema,validate_table):
    clean,requirements=redact(validate_schema(schema),nodes)
    found={};pending=references(clean,nodes)
    while pending:
        ident=min(pending);pending.remove(ident)
        if ident in found:continue
        table=get_table(c,ident)
        if not table:raise ValueError("Package dependency is missing")
        name,columns=validate_table(table);found[ident]={"id":ident,"name":name,"columns":columns}
        if len(found)>20:raise ValueError("Packages support at most 20 table dependencies")
        pending.update(col["target_table"] for col in columns if col["type"]=="relation" and col["target_table"] not in found)
    content={"format":FORMAT,"schema":clean,"tables":[found[k] for k in sorted(found)],"requirements":requirements}
    if len(encoded(content))>MAX_BYTES:raise ValueError("Package exceeds size limit")
    return {**content,"sha256":hash_content(content)}
def import_package(c,body,nodes,validate_schema,validate_table,get_table,check_bindings,check_relations):
    if body.get("confirm") is not True:raise ValueError("Confirm creation of a new draft and empty tables")
    package=body.get("package");name=body.get("name")
    if not isinstance(name,str) or not name.strip() or len(name)>100:raise ValueError("Enter a new application name")
    if not isinstance(package,dict) or set(package)!={"format","schema","tables","requirements","sha256"} or package["format"]!=FORMAT:raise ValueError("Unsupported package format")
    content={k:v for k,v in package.items() if k!="sha256"}
    if len(encoded(content))>MAX_BYTES or hash_content(content)!=package["sha256"]:raise ValueError("Invalid package checksum or size")
    schema=validate_schema(package["schema"])
    safe,expected=redact(schema,nodes)
    if safe!=schema:raise ValueError("Packages must not contain active external bindings")
    req=package["requirements"]
    if not isinstance(req,list) or len(req)>101 or any(not isinstance(x,dict) or x.get("kind") not in ("workflow","api","sap") or set(x)!=({"kind"} if x.get("kind")=="workflow" else {"kind","node_id"}) for x in req):raise ValueError("Invalid integration requirements")
    if [x for x in req if x["kind"]!="workflow"]!=expected:raise ValueError("Integration requirements do not match app components")
    if sum(x["kind"]=="workflow" for x in req)>1:raise ValueError("Duplicate workflow requirement")
    raw=package["tables"]
    if not isinstance(raw,list) or len(raw)>20:raise ValueError("Invalid package tables")
    definitions={}
    for t in raw:
        if not isinstance(t,dict) or set(t)!={"id","name","columns"} or not isinstance(t["id"],str) or not re.fullmatch(r"[a-f0-9]{24}",t["id"]) or t["id"] in definitions:raise ValueError("Invalid or duplicate package table ID")
        table_name,columns=validate_table(t);definitions[t["id"]]={"name":table_name,"columns":columns}
    required=references(schema,nodes);seen=set()
    while required:
        tid=required.pop()
        if tid in seen:continue
        if tid not in definitions:raise ValueError("Missing table dependency")
        seen.add(tid);required.update(col["target_table"] for col in definitions[tid]["columns"] if col["type"]=="relation" and col["target_table"] not in seen)
    if seen!=set(definitions):raise ValueError("Unreferenced package tables")
    if c.execute("SELECT count(*) FROM data_tables").fetchone()[0]+len(definitions)>100:raise ValueError("Maximum 100 tables")
    mapping={tid:secrets.token_hex(12) for tid in definitions}
    for tid,t in definitions.items():
        # Prefix to keep imported tables separate; never reuse destination tables.
        label=name.strip()[:45]+" / "+t["name"][:50]
        if c.execute("SELECT 1 FROM data_tables WHERE name=?",(label,)).fetchone():raise ValueError("Imported table name already exists; use a different app name")
        for col in t["columns"]:
            if col["type"]=="relation":col["target_table"]=mapping[col["target_table"]]
        c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",(mapping[tid],label,json.dumps(t["columns"])))
    for tid,t in definitions.items():check_relations(c,mapping[tid],t["columns"],get_table)
    if schema.get("data_binding"):schema["data_binding"]["table_id"]=mapping[schema["data_binding"]["table_id"]]
    for n in nodes(schema):
        if n["type"] in ("data_table","live_metric","bar_chart") and n.get("table_id"):n["table_id"]=mapping[n["table_id"]]
    schema["name"]=name.strip()
    schema=validate_schema(schema);check_bindings(c,schema)
    ident=secrets.token_hex(12)
    c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
    return {"id":ident,"tables_created":len(mapping),"requirements":req}
