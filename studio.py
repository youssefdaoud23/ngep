import os, json, sqlite3, secrets, time, hmac, threading, re, ipaddress, datetime, ssl, socket
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from contextlib import contextmanager
import api_designer
import automation
import native_workflow
import workflow_store
import workflow_runs
import samples
import reusable_blocks
import ai_builder
import sap_connector
import identity
import vault
import oidc
import analytics
import business_rules
import agent_access
import database
import data_query
import sap_demo
import sap_transactions
import offline_sync
import app_package
import diagnostics
import migration_analyzer
import migration_bundle
import planet9_inventory
import planet9_conversion
import ui5_assets
import request_json
DEMO_SERVICE=None

DB = os.getenv("NGEP_DB", "studio.db")
PG_DSN,PG_SCHEMA=database.pg_settings()
VAULT_KEY_FILE=os.getenv("NGEP_VAULT_KEY_FILE",DB+".vault-key")
VAULT=None
USER = os.getenv("NGEP_ADMIN_USER", "admin")
PASSWORD = os.getenv("NGEP_ADMIN_PASSWORD", "")
TLS_CERT=os.getenv("NGEP_TLS_CERT_FILE","")
TLS_KEY=os.getenv("NGEP_TLS_KEY_FILE","")
SECURE = bool(TLS_CERT) or os.getenv("NGEP_SECURE_COOKIE", "false").lower() == "true"
HOOK = os.getenv("N8N_WEBHOOK_URL", "")
TOKEN = os.getenv("N8N_WEBHOOK_TOKEN", "")
WEB = Path(__file__).parent / "web"
try:
    API_ORIGINS, API_TOKENS = api_designer.config()
    WORKFLOW_TARGETS = automation.configure()
    AI_PROVIDERS = ai_builder.config()
    SAP_SERVICES = sap_connector.config()
    OIDC=oidc.config(bool(TLS_CERT and TLS_KEY))
except ValueError as exc:
    raise SystemExit("Invalid integration configuration: "+str(exc))
SESSIONS, ATTEMPTS = {}, {}
LOCK = threading.Lock()
LEGACY_TYPES = {"text", "textarea", "number", "checkbox", "heading"}
INPUT_TYPES = {"text", "textarea", "number", "checkbox", "email", "date", "select", "radio", "switch", "time", "url"}
STATIC_TYPES = {"heading", "paragraph", "divider", "data_table", "api_result", "sap_result", "callout", "badge", "metric", "spacer", "live_metric", "bar_chart", "action_button"}
CONTAINER_TYPES = {"section", "columns"}
TYPES = INPUT_TYPES | STATIC_TYPES | CONTAINER_TYPES
MAX_NODES = 100
MAX_DEPTH = 4
MAX_PAGES = 20

PRIVATE_RANGES = tuple(ipaddress.IPv4Network(s) for s in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
DEFAULT_NETWORKS = ",".join(str(n) for n in PRIVATE_RANGES)
PROXY_HEADERS = ("Forwarded","X-Forwarded-For","X-Real-IP","CF-Connecting-IP","True-Client-IP")

def parse_allowed_networks(raw):
    networks = [ipaddress.IPv4Network("127.0.0.1/32")]
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry: raise ValueError("NGEP_ALLOWED_NETWORKS requires comma-separated private IPv4 CIDRs")
        network = ipaddress.IPv4Network(entry, strict=True)
        if not any(network.subnet_of(private) for private in PRIVATE_RANGES) and network != networks[0]:
            raise ValueError("NGEP_ALLOWED_NETWORKS accepts only RFC1918 subnets or 127.0.0.1/32")
        networks.append(network)
    return tuple(networks)

def allowed_peer(peer, networks):
    try:
        address = ipaddress.IPv4Address(peer)
    except ValueError:
        return False
    return any(address in network for network in networks)

try:
    ALLOWED_NETWORKS = parse_allowed_networks(os.getenv("NGEP_ALLOWED_NETWORKS", DEFAULT_NETWORKS))
except ValueError as exc:
    raise SystemExit("Invalid NGEP_ALLOWED_NETWORKS: "+str(exc))


@contextmanager
def db():
    con = database.connect(DB,PG_DSN,PG_SCHEMA)
    try:
        with con:
            yield con
    finally:
        con.close()

def initialize_schema(c,recover=True):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS apps(id TEXT PRIMARY KEY, name TEXT NOT NULL, draft TEXT NOT NULL, published INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS versions(app_id TEXT NOT NULL REFERENCES apps(id), version INTEGER NOT NULL, schema TEXT NOT NULL, PRIMARY KEY(app_id,version));
    CREATE TABLE IF NOT EXISTS submissions(id TEXT PRIMARY KEY, app_id TEXT NOT NULL, version INTEGER NOT NULL, values_json TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, delivery TEXT NOT NULL, FOREIGN KEY(app_id,version) REFERENCES versions(app_id,version));
    CREATE TABLE IF NOT EXISTS data_tables(id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, columns_json TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS data_records(id TEXT PRIMARY KEY, table_id TEXT NOT NULL REFERENCES data_tables(id), values_json TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, archived INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX IF NOT EXISTS records_table_idx ON data_records(table_id,archived,created,id);
    CREATE TABLE IF NOT EXISTS api_operations(id TEXT PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE, definition TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS submission_records(submission_id TEXT PRIMARY KEY REFERENCES submissions(id), record_id TEXT NOT NULL UNIQUE REFERENCES data_records(id));
    """)
    if "draft_revision" not in {r["name"] for r in c.execute("PRAGMA table_info(apps)")}:c.execute("ALTER TABLE apps ADD COLUMN draft_revision INTEGER NOT NULL DEFAULT 1")
    data_query.initialize(c)
    sap_transactions.initialize(c,recover=recover)
    offline_sync.initialize(c)
    automation.initialize(c,recover=recover)
    workflow_store.initialize(c)
    workflow_runs.initialize(c,recover=recover)
    reusable_blocks.initialize(c)
    identity.initialize(c)
    c.execute("CREATE TABLE IF NOT EXISTS app_favorites(actor_id TEXT NOT NULL, app_id TEXT NOT NULL REFERENCES apps(id), PRIMARY KEY(actor_id,app_id))")
    oidc.initialize(c)
    agent_access.initialize(c)
    vault.create_tables(c)
    if getattr(c,'dialect',None)=='postgres':c.add_name_indexes()

def initialize():
    global VAULT
    with db() as c:
        database.prepare_backend(c,DB)
        initialize_schema(c)
        offline_sync.ensure_instance(c)
        VAULT=vault.Vault(c,VAULT_KEY_FILE)


def validate_schema(value):
    request_json.validate_tree(value)
    if not isinstance(value, dict): raise ValueError("Invalid schema")
    name = value.get("name")
    if not isinstance(name,str) or not name.strip() or len(name)>100: raise ValueError("Name must be 1–100 characters")
    base = {"name":name.strip(),"workflow":value.get("workflow") is True}
    seen = set()
    count = 0

    def identifier(raw):
        if not isinstance(raw,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",raw) or raw in seen:
            raise ValueError("Invalid or duplicate ID")
        seen.add(raw)
        return raw

    def text(raw, maximum, label, optional=False):
        if not isinstance(raw,str) or len(raw)>maximum or (not optional and not raw.strip()):
            raise ValueError("Invalid "+label)
        return raw.strip()

    def node(f, depth, legacy=False):
        nonlocal count
        count += 1
        if count>MAX_NODES or depth>MAX_DEPTH: raise ValueError("Maximum 100 components and 4 nested levels")
        if not isinstance(f,dict): raise ValueError("Invalid component")
        ident = identifier(f.get("id"))
        kind = f.get("type")
        if not isinstance(kind,str) or kind not in (LEGACY_TYPES if legacy else TYPES): raise ValueError("Invalid component type")
        label = text(f.get("label"),120,"label")
        clean={"id":ident,"type":kind,"label":label,"required":f.get("required") is True and kind in INPUT_TYPES}
        if legacy: return clean
        if "width" in f:
            if f["width"] not in ("auto","full"):raise ValueError("Invalid component width")
            clean["width"]=f["width"]
        if kind in INPUT_TYPES:
            clean["help"]=text(f.get("help",""),300,"help",True)
            if kind in {"text","textarea","email","number","url"}:
                clean["placeholder"]=text(f.get("placeholder",""),160,"placeholder",True)
        if kind in ("select","radio"):
            options=f.get("options")
            if not isinstance(options,list) or not 1<=len(options)<=50: raise ValueError("Select requires 1–50 options")
            clean["options"]=[text(v,100,"option") for v in options]
            if len(set(clean["options"]))!=len(options): raise ValueError("Duplicate select option")
        if kind=="sap_result":
            alias=f.get("service","");entity=f.get("entity","")
            if not isinstance(alias,str) or (alias and not sap_connector.ALIAS.fullmatch(alias)) or not isinstance(entity,str) or (entity and not sap_connector.ENTITY.fullmatch(entity)):raise ValueError("Invalid SAP component reference")
            clean["service"]=alias;clean["entity"]=entity
        if kind=="api_result":
            operation_id=f.get("operation_id","")
            if not isinstance(operation_id,str) or (operation_id and not re.fullmatch(r"[a-f0-9]{24}",operation_id)): raise ValueError("Invalid API operation ID")
            clean["operation_id"]=operation_id
            path=f.get("data_path","")
            if not isinstance(path,str) or len(path)>200 or (path and not re.fullmatch(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*",path)): raise ValueError("Invalid JSON data path")
            clean["data_path"]=path
            bindings=f.get("parameter_bindings",{})
            if not isinstance(bindings,dict) or len(bindings)>12 or any(not api_designer.QUERY_KEY.fullmatch(k) or not isinstance(v,str) for k,v in bindings.items()):raise ValueError("Invalid API parameter bindings")
            if bindings:clean["parameter_bindings"]=bindings
        if kind in ("data_table","live_metric","bar_chart"):
            table_id=f.get("table_id","")
            if not isinstance(table_id,str) or (table_id and not re.fullmatch(r"[a-f0-9]{24}",table_id)): raise ValueError("Invalid table ID")
            clean["table_id"]=table_id
            if kind!="data_table":clean.update(analytics.spec(f,kind))
        if kind in ("paragraph","callout"):
            clean["content"]=text(f.get("content",""),2000,"content",True)
        if kind in ("callout","badge"):
            tone=f.get("tone","info")
            if tone not in ("info","success","warning","danger","neutral"):raise ValueError("Invalid component tone")
            clean["tone"]=tone
        if kind=="metric":
            clean["value"]=text(f.get("value","0"),100,"metric value",True)
            clean["content"]=text(f.get("content",""),300,"metric description",True)
        if kind=="action_button":
            action=f.get("action","next")
            if action not in ("next","back","page","reset","submit","refresh"):raise ValueError("Invalid button action")
            target=f.get("target_page","")
            if not isinstance(target,str) or len(target)>64:raise ValueError("Invalid target page")
            clean.update(action=action,target_page=target)
        if kind=="spacer":
            size=f.get("size","medium")
            if size not in ("small","medium","large"):raise ValueError("Invalid spacer size")
            clean["size"]=size
        if kind in CONTAINER_TYPES:
            children=f.get("children")
            if not isinstance(children,list) or len(children)>MAX_NODES: raise ValueError("Invalid container children")
            clean["children"]=[node(ch,depth+1) for ch in children]
        elif "children" in f:
            raise ValueError("Only containers can have children")
        return clean

    if "pages" not in value:
        fields=value.get("fields")
        if value.get("schema_version",1)!=1 or not isinstance(fields,list) or len(fields)>MAX_NODES: raise ValueError("Invalid legacy fields")
        return {**base,"fields":[node(f,1,True) for f in fields]}
    pages=value["pages"]
    if value.get("schema_version")!=2 or "fields" in value or not isinstance(pages,list) or not 1<=len(pages)<=MAX_PAGES:
        raise ValueError("Version 2 requires 1–20 pages and no legacy fields")
    clean=[]
    for page in pages:
        if not isinstance(page,dict): raise ValueError("Invalid page")
        ident=identifier(page.get("id"))
        label=text(page.get("label"),100,"page name")
        children=page.get("children")
        if not isinstance(children,list) or len(children)>MAX_NODES: raise ValueError("Invalid page children")
        entry={"id":ident,"label":label,"children":[node(f,1) for f in children]}
        if "layout" in page:
            if page["layout"] not in ("stack","grid"):raise ValueError("Invalid page layout")
            entry["layout"]=page["layout"]
        clean.append(entry)
    result={**base,"schema_version":2,"pages":clean}
    if "launchpad" in value:
        meta=value["launchpad"]
        if not isinstance(meta,dict):raise ValueError("Invalid launchpad metadata")
        icon=meta.get("icon","app")
        if icon not in ("app","form","chart","people","inventory","finance","settings"):raise ValueError("Invalid launchpad icon")
        result["launchpad"]={"category":text(meta.get("category",""),60,"category",True),"description":text(meta.get("description",""),300,"description",True),"icon":icon}
    if "theme" in value:
        theme=value["theme"]
        if not isinstance(theme,dict):raise ValueError("Invalid app theme")
        palette=theme.get("palette","blue");density=theme.get("density","comfortable");width=theme.get("width","standard")
        if palette not in ("blue","slate","forest","amber","rose") or density not in ("comfortable","compact") or width not in ("narrow","standard","wide"):raise ValueError("Invalid app theme")
        result["theme"]={"palette":palette,"density":density,"width":width}
    if "workflow_target" in value:
        alias=value["workflow_target"]
        if not isinstance(alias,str) or not automation.ALIAS.fullmatch(alias): raise ValueError("Invalid workflow target")
        result["workflow_target"]=alias
    binding=value.get("data_binding")
    if binding is not None:
        if not isinstance(binding,dict): raise ValueError("Invalid data binding")
        table_id,mapping=binding.get("table_id"),binding.get("mapping")
        if not isinstance(table_id,str) or not re.fullmatch(r"[a-f0-9]{24}",table_id) or not isinstance(mapping,dict) or len(mapping)>MAX_NODES:
            raise ValueError("Invalid data binding")
        fields={f["id"] for f in input_fields(result)}
        if any(k not in fields or not isinstance(v,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",v) for k,v in mapping.items()) or len(set(mapping.values()))!=len(mapping):
            raise ValueError("Invalid or duplicate field mapping")
        result["data_binding"]={"table_id":table_id,"mapping":mapping}
    fields={f["id"]:f for f in input_fields(result)}
    if "rules" in value:result["rules"]=business_rules.validate(value["rules"],fields)
    hidden={r["target"] for r in result.get("rules",[]) if r["effect"] in ("show_when","hide_when")}
    page_ids={p["id"] for p in clean}
    for n in all_nodes(result):
        if n["type"]=="api_result" and any(v not in fields or v in hidden for v in n.get("parameter_bindings",{}).values()):raise ValueError("API parameters must bind to existing always-visible input fields")
        if n["type"]=="action_button" and n["action"]=="page" and n["target_page"] and n["target_page"] not in page_ids:raise ValueError("Action target page not found")
    return result

def input_fields(schema):
    def visit(nodes):
        for f in nodes:
            if f["type"] in INPUT_TYPES: yield f
            elif f["type"] in CONTAINER_TYPES: yield from visit(f["children"])
    if "pages" in schema:
        for page in schema["pages"]: yield from visit(page["children"])
    else:
        yield from visit(schema["fields"])

def default_value(kind):
    return False if kind in ("checkbox","switch") else ""

def validate_field(f,v,required=False):
    kind=f["type"]
    if kind in ("checkbox","switch"):
        if type(v) is not bool:raise ValueError("Invalid checkbox")
        if required and not v:raise ValueError(f["label"]+" is required")
    elif kind=="number":
        if v!="" and (type(v) not in (float,int) or not -1e15<=v<=1e15):raise ValueError("Invalid number")
        if required and v=="":raise ValueError(f["label"]+" is required")
    else:
        if not isinstance(v,str) or len(v)>10000:raise ValueError("Invalid text")
        if required and not v.strip():raise ValueError(f["label"]+" is required")
        if v and kind in ("select","radio") and v not in f["options"]:raise ValueError("Invalid select option")
        if v and kind=="email" and (len(v)>254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",v)):raise ValueError("Invalid email")
        if v and kind=="time" and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",v):raise ValueError("Invalid time")
        if v and kind=="url":
            u=urlsplit(v)
            if len(v)>2048 or u.scheme not in ("http","https") or not u.hostname or u.username is not None or any(ch.isspace() or ord(ch)<32 for ch in v):raise ValueError("Invalid HTTP(S) URL")
            _=u.port
        if v and kind=="date":
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",v):raise ValueError()
                datetime.date.fromisoformat(v)
            except ValueError:raise ValueError("Invalid date")
    return v

def validate_values(schema,values):
    if not isinstance(values,dict):raise ValueError("Invalid submission")
    fields={f["id"]:f for f in input_fields(schema)}
    if set(values)-set(fields):raise ValueError("Unknown field")
    rules=schema.get("rules",[])
    source_ids={r["when"]["field"] for r in rules}
    sources={k:validate_field(fields[k],values.get(k,default_value(fields[k]["type"]))) for k in source_ids}
    state=business_rules.evaluate(rules,sources)
    out={}
    for key,f in fields.items():
        default=default_value(f["type"])
        out[key]=default if key in state["hidden"] else validate_field(f,values.get(key,default),f["required"] or key in state["required"])
    if state["errors"]:raise ValueError(state["errors"][0])
    return out

COLUMN_TYPES={"text","number","boolean","date","email","relation"}
COMPATIBLE={"text":{"text","textarea","select","email","radio","time","url"},"number":{"number"},"boolean":{"checkbox","switch"},"date":{"date"},"email":{"email"},"relation":set()}

def validate_table(body):
    name,cols=body.get("name"),body.get("columns")
    if not isinstance(name,str) or not name.strip() or len(name)>100: raise ValueError("Invalid table name")
    if not isinstance(cols,list) or not 1<=len(cols)<=30: raise ValueError("Use 1–30 columns")
    seen=set(); clean=[]
    for col in cols:
        if not isinstance(col,dict): raise ValueError("Invalid column")
        key,label,kind=col.get("key"),col.get("label"),col.get("type")
        if not isinstance(key,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",key) or key in seen: raise ValueError("Column keys must be unique lowercase identifiers (1–40 characters)")
        if not isinstance(label,str) or not label.strip() or len(label)>100 or not isinstance(kind,str) or kind not in COLUMN_TYPES: raise ValueError("Invalid column label or type")
        entry={"key":key,"label":label.strip(),"type":kind,"required":col.get("required") is True}
        if kind=="relation":
            if entry["required"]:raise ValueError("Relationship columns must be optional in this release")
            target=col.get("target_table");target_label=col.get("target_label")
            if not isinstance(target,str) or not data_query.TABLE_ID.fullmatch(target) or not isinstance(target_label,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}",target_label):raise ValueError("Invalid relationship target")
            entry.update(target_table=target,target_label=target_label)
        seen.add(key);clean.append(entry)
    return name.strip(),clean

def table_info(row):
    revision=row["schema_revision"]
    columns=json.loads(row["columns_json"])
    # A table upgraded from an early evolution implementation may not have
    # introduction metadata. Fail closed for old, unpinned publications.
    for col in columns:col.setdefault("introduced_revision",revision)
    return {"id":row["id"],"name":row["name"],"columns":columns,"created":row["created"],"schema_revision":revision}

def get_table(c,ident):
    row=c.execute("SELECT * FROM data_tables WHERE id=?",(ident,)).fetchone()
    return table_info(row) if row else None

def validate_record(table,values,c):
    if not isinstance(values,dict): raise ValueError("Invalid record")
    columns={col["key"]:col for col in table["columns"]}
    if set(values)-set(columns): raise ValueError("Unknown column")
    out={}
    for key,col in columns.items():
        v=values.get(key)
        if v is None or v=="":
            if col["required"]: raise ValueError(col["label"]+" is required")
            out[key]=None; continue
        kind=col["type"]
        if kind=="relation":
            data_query.validate_reference(c,col,v)
        elif kind=="boolean":
            if type(v) is not bool: raise ValueError("Invalid boolean")
        elif kind=="number":
            if type(v) not in (int,float) or not -1e15<=v<=1e15: raise ValueError("Invalid number")
        else:
            if not isinstance(v,str) or len(v)>10000: raise ValueError("Invalid text")
            if col["required"] and not v.strip(): raise ValueError(col["label"]+" is required")
            if kind=="email" and (len(v)>254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",v)): raise ValueError("Invalid email")
            if kind=="date":
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",v): raise ValueError("Invalid date")
                datetime.date.fromisoformat(v)
        out[key]=v
    # Bound storage and list response size even if individual columns are valid.
    if len(json.dumps(out,ensure_ascii=False).encode())>65536: raise ValueError("Record exceeds 64 KiB")
    return out

def record_info(row):
    return {"id":row["id"],"revision":row["revision"],"created":row["created"],"updated":row["updated"],"values":json.loads(row["values_json"])}

def list_records(c,table_id,offset=0):
    rows=c.execute("SELECT * FROM data_records WHERE table_id=? AND archived=0 ORDER BY created DESC,id DESC LIMIT 51 OFFSET ?",(table_id,offset)).fetchall()
    return {"records":[record_info(r) for r in rows[:50]],"has_more":len(rows)>50,"offset":offset}

def insert_record(c,table,values):
    values=validate_record(table,values,c)
    ident=secrets.token_hex(16)
    c.execute("INSERT INTO data_records(id,table_id,values_json) VALUES(?,?,?)",(ident,table["id"],json.dumps(values,ensure_ascii=False)))
    data_query.sync_links(c,table,ident,values)
    return ident

def all_nodes(schema):
    def visit(nodes):
        for f in nodes:
            yield f
            if f["type"] in CONTAINER_TYPES: yield from visit(f["children"])
    for p in schema.get("pages",[]): yield from visit(p["children"])

def get_operation(c,ident):
    row=c.execute("SELECT * FROM api_operations WHERE id=?",(ident,)).fetchone()
    return {"id":row["id"],**json.loads(row["definition"]),"created":row["created"]} if row else None

def rest_tokens(c):
    return VAULT.rest_tokens(c,API_TOKENS)

def integration_bindings():
    result=[{"kind":"rest_bearer","binding":o,"label":o,"alias":""} for o in API_ORIGINS if o.startswith("https://")]
    for alias,s in SAP_SERVICES.items():
        if s.get("credential_alias"):
            binding=sap_binding(alias,s)
            for kind in ("sap_basic","sap_bearer"):
                result.append({"kind":kind,"binding":binding,"label":s["label"],"alias":s["credential_alias"]})
    for alias,t in WORKFLOW_TARGETS.items():
        if t.get("credential_alias"):
            result.append({"kind":"workflow_bearer","binding":workflow_binding(alias,t),"label":alias,"alias":t["credential_alias"]})
    return result

def sap_binding(alias,service):
    import hashlib
    return alias+":"+hashlib.sha256(json.dumps([service["origin"],service["root"],service["client"]],separators=(",",":")).encode()).hexdigest()
def workflow_binding(alias,target):
    return alias+":"+automation.fingerprint(target)
def sap_service(c,alias):
    s=SAP_SERVICES.get(alias)
    if not s:return None
    cred=s.get("credential_alias")
    if not cred:return s
    binding=sap_binding(alias,s)
    for kind in ("sap_basic","sap_bearer"):
        secret=VAULT.integration_get(c,cred,kind,binding)
        if secret:return {**s,**secret}
    raise ValueError("SAP credential missing, disabled or bound to a different service")
def workflow_targets(c):
    out={}
    for alias,t in WORKFLOW_TARGETS.items():
        cred=t.get("credential_alias")
        if not cred:out[alias]=t;continue
        secret=VAULT.integration_get(c,cred,"workflow_bearer",workflow_binding(alias,t))
        out[alias]={**t,"token":secret["token"] if secret else "","credential_ready":bool(secret)}
    return out

def check_bindings(c,schema,publishing=False):
    if publishing and schema.get("workflow") and schema.get("workflow_target","default")!="default" and schema["workflow_target"] not in WORKFLOW_TARGETS:
        raise ValueError("Workflow target is not configured")
    for node in all_nodes(schema):
        if node["type"]=="action_button" and publishing and node["action"]=="page" and not node["target_page"]:raise ValueError("Choose a target page for each navigation button")
        if node["type"]=="sap_result" and publishing:
            service=sap_service(c,node["service"])
            if not service or not node["entity"] or (service["entities"] is not None and node["entity"] not in service["entities"]):raise ValueError("Configure an approved SAP service and entity set")
        if node["type"]=="api_result":
            ident=node.get("operation_id","")
            if not ident and not publishing: continue
            operation=get_operation(c,ident)
            if not operation or operation["method"]!="GET": raise ValueError("Select a GET operation for each API result")
            if set(node.get("parameter_bindings",{}))-set(operation.get("query_parameters",[])):raise ValueError("API parameter is not approved by the operation")
            if publishing: api_designer.validate_operation(operation,API_ORIGINS,rest_tokens(c))
        if node["type"] in ("data_table","live_metric","bar_chart"):
            ident=node.get("table_id","")
            if not ident and not publishing: continue
            table=get_table(c,ident)
            if not table:raise ValueError("Select a valid table for each data component")
            if node["type"]!="data_table":analytics.validate(table,node["type"],node,publishing)
            elif publishing:node["visible_columns"]=[col["key"] for col in table["columns"]]
    binding=schema.get("data_binding")
    if not binding: return
    table=get_table(c,binding["table_id"])
    if not table: raise ValueError("Unknown binding table")
    fields={f["id"]:f for f in input_fields(schema)}
    columns={col["key"]:col for col in table["columns"]}
    for key,col in binding["mapping"].items():
        if col not in columns or key not in fields or fields[key]["type"] not in COMPATIBLE[columns[col]["type"]]:
            raise ValueError("Incompatible field mapping")
    if publishing:
        if not binding["mapping"]: raise ValueError("Map at least one field before publishing")
        hidden_targets={r["target"] for r in schema.get("rules",[]) if r["effect"] in ("show_when","hide_when")}
        if any(key in hidden_targets and columns[col]["required"] for key,col in binding["mapping"].items()):raise ValueError("Conditionally hidden fields cannot map to required table columns")
        missing=[col["label"] for col in table["columns"] if col["required"] and col["key"] not in binding["mapping"].values()]
        if missing: raise ValueError("Map required columns: "+", ".join(missing))

class BoundedServer(ThreadingHTTPServer):
    request_queue_size=64
    def __init__(self,addr,handler,context=None):
        self.slots=threading.BoundedSemaphore(32)
        self.tls_context=context
        super().__init__(addr,handler)
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            diagnostics.event("overload");self.shutdown_request(request);return
        try:super().process_request(request,client_address)
        except Exception:
            self.slots.release();raise
    def process_request_thread(self,request,client_address):
        try:
            request.settimeout(20)
            if self.tls_context:
                try:request=self.tls_context.wrap_socket(request,server_side=True)
                except (OSError,ssl.SSLError):return
            super().process_request_thread(request,client_address)
        finally:
            request.close();self.slots.release()

def tls_context():
    if bool(TLS_CERT)!=bool(TLS_KEY):raise SystemExit("Configure both TLS certificate and key")
    if not TLS_CERT:return None
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(TLS_CERT,TLS_KEY)
    return ctx

class Handler(BaseHTTPRequestHandler):
    server_version = "NGEP"
    def log_request(self,code="-",size="-"):
        self.log_message("HTTP %s %s",getattr(self,"command","unknown") if getattr(self,"command","") in ("GET","POST") else "other",code)
    def log_error(self,*args):self.log_message("HTTP handler error")
    def respond(self,status,data,ctype="application/json",cookie=None):
        if ctype=="application/json": data=json.dumps(data,allow_nan=False).encode()
        self.response_status=status
        self.send_response(status)
        self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if cookie: self.send_header("Set-Cookie",cookie)
        self.end_headers()
        self.wfile.write(data)

    def ui5_static(self,file,mime,frame=False,immutable=False):
        data=file.read_bytes()
        self.response_status=200
        self.send_response(200)
        self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","public, max-age=86400, immutable" if immutable else "no-store")
        self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy",ui5_assets.FRAME_POLICY if frame else ui5_assets.ASSET_POLICY)
        self.send_header("X-Frame-Options","SAMEORIGIN" if frame else "DENY")
        # CORS for opaque sandbox only on static resource responses; no credentials.
        if not frame:self.send_header("Access-Control-Allow-Origin","null")
        self.end_headers();self.wfile.write(data)

    def body(self):
        if self.headers.get_content_type()!="application/json": raise ValueError("Expected JSON")
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1 or self.headers.get("Transfer-Encoding") is not None or not re.fullmatch(r"[0-9]{1,6}",lengths[0]):raise ValueError("Invalid request framing")
        n=int(lengths[0])
        if not 0<n<=262144: raise ValueError("Invalid body size")
        raw=self.rfile.read(n)
        if len(raw)!=n:raise ValueError("Incomplete request body")
        v=request_json.loads(raw)
        if not isinstance(v,dict): raise ValueError("Expected object")
        return v

    def session(self):
        from http.cookies import SimpleCookie, CookieError
        try:
            cookie=SimpleCookie(self.headers.get("Cookie",""))
            sid=cookie["ngep"].value if "ngep" in cookie else ""
        except CookieError: return "",None
        with LOCK:
            item=SESSIONS.get(sid)
            if item and item[1]<=time.time():
                SESSIONS.pop(sid,None)
                item=None
        if item:
            with db() as c: actor=identity.refresh(c,item[2],item[3],USER)
            if not actor:
                with LOCK: SESSIONS.pop(sid,None)
                return sid,None
            self.actor=actor
        return sid,item

    def cookie(self,sid,age):
        return "ngep="+sid+"; Path=/; HttpOnly; SameSite=Strict; Max-Age="+str(age)+("; Secure" if SECURE else "")

    def do_GET(self): self.dispatch("GET")
    def do_POST(self): self.dispatch("POST")

    def dispatch(self,method):
        started=time.monotonic()
        if not allowed_peer(self.client_address[0], ALLOWED_NETWORKS) or any(h in self.headers for h in PROXY_HEADERS):
            self.close_connection = True
            diagnostics.record(403,time.monotonic()-started)
            return self.respond(403,{"error":"Direct access from an allowed private network is required"})
        path=urlsplit(self.path).path
        self.actor=None;self.response_status=500
        try: self.route(method,path)
        except (ValueError,TypeError,OverflowError) as exc: self.respond(400,{"error":str(exc)})
        except Exception:
            self.log_error("Unhandled request failure")
            self.respond(500,{"error":"Internal server error"})
        finally:
            if path.startswith("/api/") and path not in ("/api/session","/api/admin/audit"):
                try:
                    actor=self.actor or {}
                    with db() as c: identity.audit(c,actor.get("username","anonymous"),actor.get("role","none"),method,path,self.response_status,self.client_address[0])
                except Exception:diagnostics.event("audit_errors");self.log_error("Audit persistence failed")
            diagnostics.record(self.response_status,time.monotonic()-started)

    def redirect(self,url,cookies=()):
        self.response_status=303;self.send_response(303)
        self.send_header("Location",url);self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Length","0")
        for cookie in cookies:self.send_header("Set-Cookie",cookie)
        self.end_headers()
    def issue_session(self,actor):
        self.actor=actor;now=time.time();sid,csrf=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        with LOCK:
            for key,item in list(SESSIONS.items()):
                if item[1]<=now:SESSIONS.pop(key,None)
            if len(SESSIONS)>=1000:raise ValueError("Session limit reached; try later")
            SESSIONS[sid]=(csrf,now+28800,actor["id"],actor["revision"])
            ATTEMPTS.pop(self.client_address[0],None)
        return sid,csrf
    def agent_transport(self):
        return isinstance(self.connection,ssl.SSLSocket) or self.client_address[0]=="127.0.0.1"
    def agent_route(self,method,path):
        if not self.agent_transport():return self.respond(403,{"error":"Agent API requires HTTPS or direct loopback"})
        # Bearer auth is a separate boundary, never a session or an administrator identity.
        with db() as c:
            if method=="POST":c.execute("BEGIN IMMEDIATE")
            actor=agent_access.authenticate(c,self.headers.get("Authorization",""))
            if not actor:return self.respond(401,{"error":"Invalid or expired agent credential"})
            self.actor={"username":"agent:"+actor["id"],"role":"agent"}
            if method=="GET" and path=="/api/agent/apps":return self.respond(200,agent_access.apps(c,actor))
            match=re.fullmatch(r"/api/agent/apps/([a-f0-9]{24})/(draft|proposal)",path)
            if not match:return self.respond(404,{"error":"Unknown agent operation"})
            ident,action=match.groups()
            if not agent_access.allowed(c,actor,ident):return self.respond(404,{"error":"Application not found"})
            app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
            if not app:return self.respond(404,{"error":"Application not found"})
            if method=="GET" and action=="draft":return self.respond(200,{"id":ident,"schema":json.loads(app["draft"]),"revision":app["draft_revision"],"published":app["published"]})
            if method=="POST" and action=="proposal":
                if actor["mode"]!="propose":return self.respond(403,{"error":"Read-only credential"})
                pid=agent_access.proposal(c,actor,app,self.body(),validate_schema,check_bindings)
                c.commit()
                return self.respond(201,{"id":pid,"status":"pending"})
            return self.respond(405,{"error":"Method not supported"})
    def route(self,method,path):
        if path.startswith("/api/") and self.headers.get("Origin")=="null":return self.respond(403,{"error":"Opaque browser origins cannot access NGEP APIs"})
        if path.startswith("/api/agent/"):return self.agent_route(method,path)
        if method=="GET":
            if path.startswith("/ui5/"):
                static={"/ui5/preview.html":("ui5-preview.html","text/html; charset=utf-8"),"/ui5/preview.js":("ui5-preview.js","text/javascript; charset=utf-8"),"/ui5/preview.css":("ui5-preview.css","text/css; charset=utf-8")}
                if path in static:
                    if not ui5_assets.available(WEB):return self.respond(404,{"error":"OpenUI5 compatibility assets are not installed"})
                    name,mime=static[path]
                    return self.ui5_static(WEB/name,mime,frame=path.endswith(".html"))
                resource=ui5_assets.resource(WEB,path)
                if resource:return self.ui5_static(*resource,immutable=True)
                return self.respond(404,{"error":"OpenUI5 resource not found"})
            if path=="/health": return self.respond(200,{"status":"ok"})
            if path=="/ready":
                try:
                    if not PG_DSN and not Path(DB).is_file():raise RuntimeError()
                    with db() as c:ok=diagnostics.ready(c)
                except Exception:ok=False
                return self.respond(200 if ok else 503,{"status":"ready" if ok else "unavailable"})
            assets={"/":("index.html","text/html; charset=utf-8"),"/studio.js":("studio.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/designer-ui.js":("generated/designer-ui.js","text/javascript; charset=utf-8"),"/offline.js":("offline.js","text/javascript; charset=utf-8"),"/sw.js":("sw.js","text/javascript; charset=utf-8"),"/manifest.webmanifest":("manifest.webmanifest","application/manifest+json"),"/icon.svg":("icon.svg","image/svg+xml")}
            if path in assets:
                file,ctype=assets[path]
                if path=="/designer-ui.js" and not (WEB/file).is_file():return self.respond(200,b"/* Optional frontend bundle not built; use source-only palette. */",ctype)
                return self.respond(200,(WEB/file).read_bytes(),ctype)
        if method=="GET" and path=="/api/oidc/status":
            return self.respond(200,{"enabled":bool(OIDC),"label":OIDC["label"] if OIDC else ""})
        if method=="GET" and path=="/api/oidc/start":
            if not OIDC:return self.respond(404,{"error":"SSO not configured"})
            url,browser=oidc.start(OIDC)
            return self.redirect(url,[oidc.state_cookie(browser)])
        if method=="GET" and path=="/api/oidc/callback":
            if not OIDC:return self.respond(404,{"error":"SSO not configured"})
            try:
                q=parse_qs(urlsplit(self.path).query,max_num_fields=20)
                if any(len(v)!=1 for v in q.values()):raise ValueError("Ambiguous SSO callback")
                record=oidc.consume(q.get("state",[""])[0],oidc.read_cookie(self.headers.get("Cookie","")))
                if "error" in q or q.get("iss",[OIDC["issuer"]])[0]!=OIDC["issuer"]:raise ValueError("Identity provider rejected login")
                subject=oidc.exchange(OIDC,q.get("code",[""])[0],record)
                with db() as c:actor=oidc.linked_user(c,OIDC,subject)
                if not actor:raise ValueError("No enabled account linked to this identity")
                sid,csrf=self.issue_session(actor)
                return self.redirect("/",[self.cookie(sid,28800),oidc.state_cookie("",0)])
            except ValueError:
                return self.redirect("/?sso=failed",[oidc.state_cookie("",0)])
        if method=="POST" and path=="/api/login":
            b=self.body()
            ip=self.client_address[0]; now=time.time()
            with LOCK:
                for key,(_,until) in list(ATTEMPTS.items()):
                    if until<=now: ATTEMPTS.pop(key,None)
                count,until=ATTEMPTS.get(ip,(0,now+60))
                if count>=10: return self.respond(429,{"error":"Too many attempts; try again in a minute"})
                ATTEMPTS[ip]=(count+1,until)
            u,p=b.get("user"),b.get("password")
            with db() as c: actor=identity.authenticate(c,u,p,USER,PASSWORD)
            if not actor:return self.respond(401,{"error":"Invalid credentials"})
            sid,csrf=self.issue_session(actor)
            with db() as c:scope=offline_sync.scope(c,actor["id"])
            return self.respond(200,{"csrf":csrf,"user":actor["username"],"role":actor["role"],"bootstrap":actor["id"]=="root","offline_scope":scope},cookie=self.cookie(sid,28800))
        sid,session=self.session()
        if not session: return self.respond(401,{"error":"Sign in required"})
        if method=="GET" and path=="/api/session":
            with db() as c:scope=offline_sync.scope(c,self.actor["id"])
            return self.respond(200,{"csrf":session[0],"user":self.actor["username"],"role":self.actor["role"],"bootstrap":self.actor["id"]=="root","offline_scope":scope})
        if method=="POST" and not hmac.compare_digest(self.headers.get("X-CSRF-Token","").encode(),session[0].encode()):
            return self.respond(403,{"error":"Invalid CSRF token"})
        if not identity.allowed_route(self.actor["role"],method,path):
            return self.respond(403,{"error":"Access denied"})
        if method=="POST" and path=="/api/account/password":
            if self.actor["id"]=="root":raise ValueError("Bootstrap password is configured in .env")
            body=self.body()
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                row=c.execute("SELECT * FROM users WHERE id=?",(self.actor["id"],)).fetchone()
                if not row or not row["enabled"] or row["revision"]!=self.actor["revision"] or not identity.verify(body.get("current"),row["password_hash"]):return self.respond(403,{"error":"Invalid current password or expired session"})
                encoded=identity.password_hash(body.get("password"))
                c.execute("UPDATE users SET password_hash=?,revision=revision+1 WHERE id=?",(encoded,self.actor["id"]))
                c.commit()
            return self.respond(200,{"ok":True},cookie=self.cookie("",0))
        if method=="GET" and path=="/api/admin/diagnostics":
            with db() as c:return self.respond(200,diagnostics.report(c))
        if path=="/api/admin/agents":
            with db() as c:
                if method=="GET":return self.respond(200,agent_access.keys(c))
                if not self.agent_transport():return self.respond(403,{"error":"Credential issuance requires HTTPS or direct loopback"})
                body=self.body()
                c.execute("BEGIN IMMEDIATE")
                result=agent_access.issue(c,body);c.commit()
                return self.respond(201,result)
        revoke_match=re.fullmatch(r"/api/admin/agents/([a-f0-9]{24})/revoke",path)
        if method=="POST" and revoke_match:
            if self.body().get("confirm") is not True:raise ValueError("Confirm revocation")
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                result=c.execute("UPDATE agent_keys SET revoked=1 WHERE id=?",(revoke_match.group(1),))
                if not result.rowcount:return self.respond(404,{"error":"Credential not found"})
                c.commit()
            return self.respond(200,{"ok":True})
        if method=="GET" and path=="/api/agent-proposals":
            offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
            if not 0<=offset<=100000:raise ValueError("Invalid offset")
            with db() as c:return self.respond(200,agent_access.list_proposals(c,offset))
        proposal_match=re.fullmatch(r"/api/agent-proposals/([a-f0-9]{24})",path)
        if proposal_match:
            ident=proposal_match.group(1)
            with db() as c:
                if method=="GET":
                    result=agent_access.detail(c,ident)
                    return self.respond(200,result) if result else self.respond(404,{"error":"Proposal not found"})
                c.execute("BEGIN IMMEDIATE")
                result=agent_access.review(c,ident,self.actor["username"],self.body(),validate_schema,check_bindings)
                if not result:return self.respond(404,{"error":"Proposal not found"})
                c.commit()
            return self.respond(200,{"ok":True})
        if path=="/api/admin/credentials":
            with db() as c:
                if method=="GET":return self.respond(200,{"credentials":VAULT.integration_list(c),"bindings":integration_bindings(),"legacy_rest_aliases":sorted(API_TOKENS)})
                body=self.body()
                alias,kind,binding=body.get("alias"),body.get("kind"),body.get("binding")
                if not any(x["kind"]==kind and x["binding"]==binding and (not x["alias"] or x["alias"]==alias) for x in integration_bindings()):
                    raise ValueError("Select an approved destination and credential alias")
                c.execute("BEGIN IMMEDIATE")
                revision=VAULT.integration_save(c,alias,kind,binding,body,API_TOKENS)
                c.commit()
                return self.respond(200,{"revision":revision})
        if path=="/api/admin/providers":
            with db() as c:
                if method=="GET":return self.respond(200,VAULT.catalog(c,AI_PROVIDERS,admin=True))
                body=self.body();alias=body.get("alias")
                c.execute("BEGIN IMMEDIATE")
                revision=VAULT.save(c,AI_PROVIDERS,alias,body)
                c.commit()
                return self.respond(200,{"revision":revision})
        provider_match=re.fullmatch(r"/api/admin/providers/([a-zA-Z0-9_-]{1,64})/(test|remove)",path)
        if method=="POST" and provider_match:
            alias,action=provider_match.groups();body=self.body()
            if body.get("confirm") is not True:raise ValueError("Explicit confirmation required")
            if action=="remove":
                with db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    VAULT.remove(c,AI_PROVIDERS,alias,body.get("revision"))
                    c.commit()
                return self.respond(200,{"ok":True})
            with db() as c:provider=VAULT.resolve(c,AI_PROVIDERS,alias)
            if not provider:raise ValueError("Provider missing or disabled")
            start=time.monotonic()
            ai_builder.generate(provider,"Create a simple contact form with one required email field.",validate_schema)
            return self.respond(200,{"ok":True,"elapsed_ms":round((time.monotonic()-start)*1000)})
        if path=="/api/admin/users":
            with db() as c:
                if method=="GET":
                    rows=identity.users(c,USER)
                    if OIDC:
                        for row in rows:
                            if not row.get("bootstrap"):row["oidc_subject"]=oidc.subject_for(c,OIDC,row["id"])
                    return self.respond(200,rows)
                c.execute("BEGIN IMMEDIATE")
                ident=identity.create(c,self.body(),USER)
                c.commit()
                return self.respond(201,{"id":ident})
        user_match=re.fullmatch(r"/api/admin/users/([a-f0-9]{24})",path)
        if user_match and method=="POST":
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                body=self.body()
                identity.update(c,user_match.group(1),body,self.actor["id"])
                if "oidc_subject" in body:
                    if not OIDC:raise ValueError("SSO is not configured")
                    oidc.link(c,OIDC,user_match.group(1),body["oidc_subject"])
                c.commit()
            return self.respond(200,{"ok":True})
        if method=="GET" and path=="/api/admin/audit":
            offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
            if not 0<=offset<=100000:raise ValueError("Invalid offset")
            with db() as c:return self.respond(200,identity.list_audit(c,offset))
        if method=="POST" and path=="/api/logout":
            with LOCK: SESSIONS.pop(sid,None)
            return self.respond(200,{"ok":True},cookie=self.cookie("",0))
        if method=="GET" and path=="/api/sap/services":
            catalog=sap_connector.public_catalog(SAP_SERVICES)
            if DEMO_SERVICE is not None and self.actor["role"]=="admin":catalog.append({"id":sap_demo.ALIAS,"label":DEMO_SERVICE["label"],"version":"v4","demo":True})
            return self.respond(200,catalog)
        if path=="/api/admin/sap-demo/history" and method=="GET":
            with db() as c:return self.respond(200,sap_transactions.history(c))
        tx_match=re.fullmatch(r"/api/admin/sap-demo/(preview|write)",path)
        if method=="POST" and tx_match:
            if DEMO_SERVICE is None:return self.respond(404,{"error":"Synthetic SAP simulator is disabled"})
            body=self.body()
            if tx_match.group(1)=="preview":return self.respond(200,sap_transactions.preview(DEMO_SERVICE,body.get("entity"),body.get("key")))
            clean=sap_transactions.canonical(body);actor=self.actor["id"]
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                old=sap_transactions.reserve(c,actor,sap_demo.ALIAS,clean);c.commit()
            if old:return self.respond(200,old)
            status,http_status=sap_transactions.execute(DEMO_SERVICE,clean)
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                result=sap_transactions.complete(c,clean["request_id"],status,http_status);c.commit()
            return self.respond(200,result)
        sap_match=re.fullmatch(r"/api/sap/services/([a-zA-Z0-9_-]{1,64})/(metadata|read)",path)
        if sap_match:
            alias,action=sap_match.groups()
            if alias==sap_demo.ALIAS:
                service=DEMO_SERVICE if self.actor["role"]=="admin" else None
            else:
                with db() as c:service=sap_service(c,alias)
            if not service:return self.respond(404,{"error":"SAP service not configured"})
            if method=="GET" and action=="metadata":return self.respond(200,sap_connector.metadata(service))
            if method=="POST" and action=="read":
                body=self.body()
                return self.respond(200,sap_connector.read(service,body.get("entity"),body.get("top",50)))
            return self.respond(405,{"error":"SAP connector only supports metadata and record reads"})
        if method=="GET" and path=="/api/ai/config":
            with db() as c:return self.respond(200,VAULT.catalog(c,AI_PROVIDERS))
        if method=="POST" and path=="/api/ai/generate":
            body=self.body()
            provider=body.get("provider")
            if not isinstance(provider,str):raise ValueError("Select a configured AI provider")
            with db() as c:configured=VAULT.resolve(c,AI_PROVIDERS,provider)
            if not configured:raise ValueError("Select a configured AI provider")
            if configured["kind"]!="ollama" and body.get("confirm_external") is not True: raise ValueError("Confirm sending the prompt to the external AI provider")
            schema=ai_builder.generate(configured,body.get("prompt"),validate_schema)
            fields=list(input_fields(schema))
            if not fields: raise ValueError("Generated application has no input components")
            columns=[]
            if len(fields)<=30: columns,_=ai_builder.table_plan(schema,fields)
            return self.respond(200,{"schema":schema,"columns":columns,"provider":provider,"model":configured["model"]})
        if method=="POST" and path=="/api/ai/create":
            body=self.body()
            if body.get("confirm") is not True: raise ValueError("Review and confirm the draft before creating")
            schema=validate_schema(body.get("schema"))
            if "pages" not in schema or schema.get("workflow") or "data_binding" in schema or "workflow_target" in schema or any(n["type"] not in ai_builder.ALLOWED for n in all_nodes(schema)):
                raise ValueError("AI draft cannot reference existing integrations or execute workflows")
            fields=list(input_fields(schema))
            if not fields: raise ValueError("Application must contain an input")
            ident=secrets.token_hex(12);table_id=None
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                if body.get("create_table") is True:
                    if c.execute("SELECT count(*) FROM data_tables").fetchone()[0]>=100: raise ValueError("Maximum 100 tables")
                    columns,mapping=ai_builder.table_plan(schema,fields)
                    name,columns=validate_table({"name":body.get("table_name"),"columns":columns})
                    if c.execute("SELECT 1 FROM data_tables WHERE name=?",(name,)).fetchone(): return self.respond(409,{"error":"Table name already exists; choose another"})
                    table_id=secrets.token_hex(12)
                    c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",(table_id,name,json.dumps(columns)))
                    schema["data_binding"]={"table_id":table_id,"mapping":mapping}
                    if sum(1 for _ in all_nodes(schema))<MAX_NODES:
                        schema["pages"][-1]["children"].append({"id":secrets.token_hex(12),"type":"data_table","label":"Saved records","required":False,"table_id":table_id})
                    schema=validate_schema(schema)
                check_bindings(c,schema)
                c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
                c.commit()
            return self.respond(201,{"id":ident,"table_id":table_id})
        if method=="GET" and path=="/api/connections/config":
            with db() as c:return self.respond(200,{"origins":API_ORIGINS,"token_aliases":sorted(rest_tokens(c))})
        if path=="/api/connections":
            with db() as c:
                if method=="GET":
                    return self.respond(200,[{"id":r["id"],**json.loads(r["definition"]),"created":r["created"]} for r in c.execute("SELECT * FROM api_operations ORDER BY name")])
                operation=api_designer.validate_operation(self.body(),API_ORIGINS,rest_tokens(c))
                c.execute("BEGIN IMMEDIATE")
                if c.execute("SELECT count(*) FROM api_operations").fetchone()[0]>=100: raise ValueError("Maximum 100 API operations")
                if c.execute("SELECT 1 FROM api_operations WHERE name=?",(operation["name"],)).fetchone(): return self.respond(409,{"error":"Operation name already exists"})
                ident=secrets.token_hex(12)
                c.execute("INSERT INTO api_operations(id,name,definition) VALUES(?,?,?)",(ident,operation["name"],json.dumps(operation)))
                c.commit()
                return self.respond(201,{"id":ident})
        operation_match=re.fullmatch(r"/api/connections/([a-f0-9]{24})(?:/(run))?",path)
        if operation_match:
            ident,action=operation_match.groups()
            with db() as c: operation=get_operation(c,ident)
            if not operation: return self.respond(404,{"error":"Operation not found"})
            if method=="GET" and not action: return self.respond(200,operation)
            if method=="POST" and action=="run":
                body=self.body()
                if operation["method"]!="GET" and body.get("confirm") is not True: return self.respond(400,{"error":"Explicit confirmation required for non-GET operations"})
                with db() as c:tokens=rest_tokens(c)
                return self.respond(200,api_designer.execute(operation,body.get("body"),API_ORIGINS,tokens,query=body.get("query")))
            return self.respond(405,{"error":"Method not supported"})
        if path=="/api/tables":
            with db() as c:
                if method=="GET":
                    return self.respond(200,[table_info(r) for r in c.execute("SELECT * FROM data_tables ORDER BY name")])
                name,columns=validate_table(self.body())
                c.execute("BEGIN IMMEDIATE")
                if c.execute("SELECT count(*) FROM data_tables").fetchone()[0]>=100: raise ValueError("Maximum 100 tables")
                if c.execute("SELECT 1 FROM data_tables WHERE name=?",(name,)).fetchone(): return self.respond(409,{"error":"Table name already exists"})
                ident=secrets.token_hex(12)
                data_query.check_relations(c,ident,columns,get_table)
                c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",(ident,name,json.dumps(columns)))
                c.commit()
                return self.respond(201,{"id":ident})
        query_match=re.fullmatch(r"/api/tables/([a-f0-9]{24})/(query|schema)",path)
        if method=="POST" and query_match:
            ident,action=query_match.groups();body=self.body()
            with db() as c:
                if action=="schema":c.execute("BEGIN IMMEDIATE")
                table=get_table(c,ident)
                if not table:return self.respond(404,{"error":"Table not found"})
                if action=="query":return self.respond(200,data_query.query(c,table,body,record_info))
                if type(body.get("expected_revision")) is not int or body["expected_revision"]!=table["schema_revision"]:return self.respond(409,{"error":"Table schema changed; reload"})
                column=body.get("column")
                if not isinstance(column,dict) or column.get("required") is True:raise ValueError("Only new optional columns are allowed")
                _,columns=validate_table({"name":table["name"],"columns":table["columns"]+[column]})
                for old,new in zip(table["columns"],columns):new["introduced_revision"]=old["introduced_revision"]
                columns[-1]["introduced_revision"]=table["schema_revision"]+1
                data_query.check_relations(c,ident,columns,get_table)
                c.execute("UPDATE data_tables SET columns_json=?,schema_revision=schema_revision+1 WHERE id=?",(json.dumps(columns),ident))
                c.commit()
                return self.respond(200,{"schema_revision":table["schema_revision"]+1})
        metric_match=re.fullmatch(r"/api/tables/([a-f0-9]{24})/analytics",path)
        if method=="POST" and metric_match:
            body=self.body()
            with db() as c:
                table=get_table(c,metric_match.group(1))
                if not table:return self.respond(404,{"error":"Table not found"})
                return self.respond(200,analytics.run(c,table,body.get("kind"),body))
        table_match=re.fullmatch(r"/api/tables/([a-f0-9]{24})(?:/records(?:/([a-f0-9]{32})(?:/(archive))?)?)?",path)
        if table_match:
            ident,record_id,action=table_match.groups()
            with db() as c:
                table=get_table(c,ident)
                if not table: return self.respond(404,{"error":"Table not found"})
                if path=="/api/tables/"+ident:
                    if method=="GET": return self.respond(200,table)
                    return self.respond(405,{"error":"Use the schema endpoint to append optional columns"})
                if method=="GET" and not record_id:
                    offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
                    if not 0<=offset<=100000: raise ValueError("Invalid offset")
                    return self.respond(200,list_records(c,ident,offset))
                if method!="POST": return self.respond(405,{"error":"Method not supported"})
                body=self.body()
                c.execute("BEGIN IMMEDIATE")
                table=get_table(c,ident)
                if not record_id:
                    rid=insert_record(c,table,body.get("values"))
                    c.commit()
                    return self.respond(201,{"id":rid})
                row=c.execute("SELECT * FROM data_records WHERE id=? AND table_id=? AND archived=0",(record_id,ident)).fetchone()
                if not row: return self.respond(404,{"error":"Record not found"})
                if type(body.get("revision")) is not int or body["revision"]!=row["revision"]:
                    return self.respond(409,{"error":"Record changed; reload before editing"})
                if action=="archive":
                    if data_query.incoming(c,record_id):return self.respond(409,{"error":"Record is referenced by active records; clear their relationships before archiving"})
                    c.execute("UPDATE data_records SET archived=1,revision=revision+1,updated=CURRENT_TIMESTAMP WHERE id=?",(record_id,))
                else:
                    values=validate_record(table,body.get("values"),c)
                    c.execute("UPDATE data_records SET values_json=?,revision=revision+1,updated=CURRENT_TIMESTAMP WHERE id=?",(json.dumps(values,ensure_ascii=False),record_id))
                    data_query.sync_links(c,table,record_id,values)
                c.commit()
                return self.respond(200,{"ok":True,"revision":row["revision"]+1})
        if method=="GET" and path=="/api/automation/runs":
            offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
            if not 0<=offset<=100000:raise ValueError("Invalid offset")
            with db() as c:return self.respond(200,workflow_runs.list_runs(c,offset))
        run_match=re.fullmatch(r"/api/automation/runs/([a-f0-9]{32})",path)
        if method=="GET" and run_match:
            with db() as c:result=workflow_runs.detail(c,run_match[1])
            return self.respond(200,result) if result else self.respond(404,{"error":"Run not found"})
        if path=="/api/automation/workflows":
            if method=="GET":
                offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
                if not 0<=offset<=100000:raise ValueError("Invalid offset")
                with db() as c:return self.respond(200,workflow_store.list_workflows(c,offset))
            if method=="POST":
                body=self.body()
                native_workflow.shape(body,("graph",))
                with db() as c:
                    result=workflow_store.create(c,body["graph"]);c.commit()
                return self.respond(201,result)
        workflow_match=re.fullmatch(r"/api/automation/workflows/([a-f0-9]{24})(?:/(publish|versions|simulate|runs))?",path)
        if workflow_match:
            ident,action=workflow_match.groups()
            try:
                with db() as c:
                    if method=="GET" and not action:
                        result=workflow_store.get(c,ident)
                    elif method=="GET" and action=="versions":
                        query=parse_qs(urlsplit(self.path).query)
                        if "version" in query:
                            result=workflow_store.snapshot(c,ident,int(query["version"][0]))
                        else:
                            offset=int(query.get("offset",["0"])[0])
                            if not 0<=offset<=100000:raise ValueError("Invalid offset")
                            result=workflow_store.history(c,ident,offset)
                    elif method=="POST" and not action:
                        body=self.body();native_workflow.shape(body,("graph","expected_revision"))
                        result=workflow_store.save(c,ident,body["graph"],body["expected_revision"])
                        c.commit()
                    elif method=="POST" and action=="publish":
                        body=self.body();native_workflow.shape(body,("expected_revision","confirm"))
                        if body["confirm"] is not True:raise ValueError("Confirm workflow publication")
                        result=workflow_store.publish(c,ident,body["expected_revision"]);c.commit()
                    elif method=="POST" and action=="runs":
                        body=self.body();native_workflow.shape(body,("version","inputs","request_id","confirm"))
                        if body["confirm"] is not True:raise ValueError("Confirm native workflow execution")
                        result,created=workflow_runs.reserve(c,ident,body["version"],self.actor["id"],body["request_id"],body["inputs"])
                        c.commit()
                        return self.respond(201 if created else 200,result) if result else self.respond(404,{"error":"Published version not found"})
                    elif method=="POST" and action=="simulate":
                        body=self.body();native_workflow.shape(body,("version","inputs"))
                        result=workflow_store.simulate(c,ident,body["version"],body["inputs"])
                    else:return self.respond(405,{"error":"Method not supported"})
            except workflow_store.Conflict as exc:return self.respond(409,{"error":str(exc)})
            return self.respond(200,result) if result is not None else self.respond(404,{"error":"Workflow or version not found"})
        if method=="POST" and path=="/api/automation/simulate":
            body=self.body()
            native_workflow.shape(body,("graph","inputs"))
            return self.respond(200,native_workflow.simulate(body["graph"],body["inputs"]))
        if method=="GET" and path=="/api/automation/targets":
            return self.respond(200,[{"alias":alias,"auto_retry":t["auto_retry"]} for alias,t in sorted(WORKFLOW_TARGETS.items())])
        if method=="GET" and path=="/api/automation/jobs":
            offset=int(parse_qs(urlsplit(self.path).query).get("offset",["0"])[0])
            if not 0<=offset<=100000: raise ValueError("Invalid offset")
            with db() as c: return self.respond(200,automation.list_jobs(c,offset))
        job_match=re.fullmatch(r"/api/automation/jobs/([a-f0-9]{32})(?:/(retry))?",path)
        if job_match:
            job_id,action=job_match.groups()
            with db() as c:
                if method=="GET" and not action:
                    job=automation.job_detail(c,job_id)
                    return self.respond(200,job) if job else self.respond(404,{"error":"Job not found"})
                if method=="POST" and action=="retry":
                    if self.body().get("confirm") is not True: raise ValueError("Confirm retry; upstream may have already executed")
                    result=automation.retry(c,job_id,workflow_targets(c))
                    if result is None: return self.respond(404,{"error":"Job not found"})
                    c.commit()
                    return self.respond(200,{"ok":True})
            return self.respond(405,{"error":"Method not supported"})
        if method=="GET" and path=="/api/launchpad":
            with db() as c:
                rows=c.execute("""SELECT a.id,a.published,v.schema, EXISTS(SELECT 1 FROM app_favorites f WHERE f.actor_id=? AND f.app_id=a.id) AS favorite
                    FROM apps a JOIN versions v ON v.app_id=a.id AND v.version=a.published
                    WHERE ?!='user' OR EXISTS(SELECT 1 FROM app_grants g WHERE g.user_id=? AND g.app_id=a.id)
                    ORDER BY a.id""",(self.actor["id"],self.actor["role"],self.actor["id"]))
                apps=[]
                for r in rows:
                    schema=json.loads(r["schema"]);meta=schema.get("launchpad",{})
                    apps.append({"id":r["id"],"name":schema["name"],"published":r["published"],"category":meta.get("category") or "Uncategorized","description":meta.get("description",""),"icon":meta.get("icon","app"),"favorite":bool(r["favorite"])})
                return self.respond(200,sorted(apps,key=lambda a:(not a["favorite"],a["name"].casefold(),a["id"])))
        favorite_match=re.fullmatch(r"/api/launchpad/([a-f0-9]{24})/favorite",path)
        if method=="POST" and favorite_match:
            ident=favorite_match.group(1);body=self.body();favorite=body.get("favorite")
            if type(favorite) is not bool:raise ValueError("Favorite must be true or false")
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                if not c.execute("SELECT 1 FROM apps WHERE id=? AND published>0",(ident,)).fetchone() or not identity.permitted(c,self.actor,ident):
                    return self.respond(404,{"error":"Application not found"})
                if favorite:c.execute("INSERT OR IGNORE INTO app_favorites VALUES(?,?)",(self.actor["id"],ident))
                else:c.execute("DELETE FROM app_favorites WHERE actor_id=? AND app_id=?",(self.actor["id"],ident))
                c.commit()
            return self.respond(200,{"favorite":favorite})
        if path=="/api/blocks":
            owner=self.actor["id"]
            if method=="GET":
                with db() as c:return self.respond(200,reusable_blocks.list_blocks(c,owner))
            body=self.body();native_workflow.shape(body,("name","schema","component_id","confirm"))
            if body["confirm"] is not True:raise ValueError("Confirm block creation")
            with db() as c:result=reusable_blocks.create(c,owner,body["name"],body["schema"],body["component_id"],validate_schema)
            return self.respond(201,result)
        block_match=re.fullmatch(r"/api/blocks/([a-f0-9]{24})/(versions|instantiate)",path)
        if block_match:
            ident,action=block_match.groups();owner=self.actor["id"]
            try:
                with db() as c:
                    if method=="GET" and action=="versions":result=reusable_blocks.history(c,owner,ident)
                    elif method=="POST" and action=="versions":
                        body=self.body();native_workflow.shape(body,("expected_version","schema","component_id","confirm"))
                        if body["confirm"] is not True:raise ValueError("Confirm block version creation")
                        result=reusable_blocks.new_version(c,owner,ident,body["expected_version"],body["schema"],body["component_id"],validate_schema)
                    elif method=="POST" and action=="instantiate":
                        body=self.body();native_workflow.shape(body,("version","confirm"))
                        if body["confirm"] is not True:raise ValueError("Confirm block insertion")
                        result=reusable_blocks.instantiate(c,owner,ident,body["version"],validate_schema)
                    else:return self.respond(405,{"error":"Method not supported"})
            except workflow_store.Conflict as exc:return self.respond(409,{"error":str(exc)})
            return self.respond(404,{"error":"Block or version not found"}) if result is None else self.respond(201 if method=="POST" and action=="versions" else 200,result)
        if path=="/api/samples":
            if method=="GET":return self.respond(200,samples.CATALOG)
            body=self.body();native_workflow.shape(body,("sample","confirm"))
            if body["confirm"] is not True:raise ValueError("Confirm sample creation")
            with db() as c:
                result=samples.create(c,body["sample"],validate_schema,validate_table,get_table,validate_record,check_bindings)
            return self.respond(201,result)
        if path=="/api/apps":
            with db() as c:
                if method=="GET":
                    if self.actor["role"]=="user":
                        rows=c.execute("SELECT a.id,a.published,v.schema FROM apps a JOIN app_grants g ON g.app_id=a.id JOIN versions v ON v.app_id=a.id AND v.version=a.published WHERE g.user_id=? ORDER BY a.id",(self.actor["id"],))
                        return self.respond(200,[{"id":r["id"],"name":json.loads(r["schema"])["name"],"published":r["published"]} for r in rows])
                    return self.respond(200,[dict(r) for r in c.execute("SELECT id,name,published FROM apps ORDER BY name,id")])
                schema=validate_schema(self.body()); ident=secrets.token_hex(12)
                check_bindings(c,schema)
                c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
            return self.respond(201,{"id":ident})
        if method=="POST" and path in ("/api/migration/analyze","/api/migration/create"):
            body=self.body()
            if sum(key in body for key in ("source","archive_b64","planet9_b64"))!=1:raise ValueError("Choose one source format")
            if "planet9_b64" in body:
                if "convert_views" in body:raise ValueError("XML ZIP conversion requires an archive")
                mode=body.get("convert_planet9",False)
                if type(mode) is not bool:raise ValueError("Invalid Neptune conversion mode")
                if path.endswith("/create") and not mode:raise ValueError("Neptune export inventory is read-only")
                report=planet9_conversion.convert(body["planet9_b64"],body.get("name"),validate_schema) if mode else planet9_inventory.analyze(body["planet9_b64"])
            elif "archive_b64" in body:
                if "convert_planet9" in body:raise ValueError("Neptune conversion requires a Neptune export")
                convert=body.get("convert_views",False)
                if path.endswith("/create") and convert is not True:raise ValueError("ZIP inventory is read-only unless literal conversion is explicitly requested")
                report=migration_bundle.analyze(body["archive_b64"],validate_schema,convert_views=convert,name=body.get("name"))
            else:
                if "convert_views" in body or "convert_planet9" in body:raise ValueError("Choose the matching source format for conversion")
                report=migration_analyzer.analyze(body.get("source"),body.get("name"),validate_schema)
            report["review_sha256"]=migration_analyzer.review_digest(report)
            if path.endswith("/analyze"):
                report["ui5_available"]=ui5_assets.available(WEB)
                return self.respond(200,report)
            if body.get("confirm") is not True or body.get("source_sha256")!=report["source_sha256"]:raise ValueError("Analyze the source and explicitly confirm creation")
            if report["candidate"] is None:raise ValueError("Migration has unresolved blockers; no application created")
            if body.get("review_sha256")!=report["review_sha256"]:raise ValueError("Migration review changed or is missing; analyze the exact candidate again")
            schema=report["candidate"];ident=secrets.token_hex(12)
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                check_bindings(c,schema)
                c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
                c.commit()
            return self.respond(201,{"id":ident,"source_sha256":report["source_sha256"],"review_sha256":report["review_sha256"],"certified":False})
        if method=="POST" and path=="/api/packages/import":
            body=self.body()
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                result=app_package.import_package(c,body,all_nodes,validate_schema,validate_table,get_table,check_bindings,data_query.check_relations)
                c.commit()
            return self.respond(201,result)
        match=re.fullmatch(r"/api/apps/([a-f0-9]{24})(?:/(publish|runtime|submit|submissions|widget|versions|package|rollback))?",path)
        if not match: return self.respond(404,{"error":"Not found"})
        ident,action=match.groups()
        with db() as c:
            app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
            if not app or not identity.permitted(c,self.actor,ident): return self.respond(404,{"error":"Application not found"})
            if method=="GET" and action is None: return self.respond(200,{"id":ident,"draft":json.loads(app["draft"]),"published":app["published"],"revision":app["draft_revision"]})
            if method=="GET" and action in ("versions","package"):
                query=parse_qs(urlsplit(self.path).query,max_num_fields=5)
                selected=query.get("version",[""])[0]
                if action=="versions" and not selected:
                    return self.respond(200,{"published":app["published"],"revision":app["draft_revision"],"versions":[{"version":r["version"],"name":json.loads(r["schema"])["name"]} for r in c.execute("SELECT version,schema FROM versions WHERE app_id=? ORDER BY version DESC LIMIT 100",(ident,))]})
                if action=="package" and selected=="draft":schema=json.loads(app["draft"])
                else:
                    if not selected:selected=str(app["published"])
                    if not re.fullmatch(r"[1-9][0-9]{0,8}",selected):raise ValueError("Select a published version or saved draft")
                    row=c.execute("SELECT schema FROM versions WHERE app_id=? AND version=?",(ident,int(selected))).fetchone()
                    if not row:return self.respond(404,{"error":"Published version not found"})
                    schema=json.loads(row["schema"])
                if action=="package":return self.respond(200,app_package.export(c,schema,get_table,all_nodes,validate_schema,validate_table))
                return self.respond(200,{"version":int(selected),"schema":schema})
            if method=="POST" and action=="rollback":
                body=self.body();target=body.get("version")
                if body.get("confirm") is not True or type(target) is not int or target<1:raise ValueError("Confirm rollback to a published version")
                c.execute("BEGIN IMMEDIATE")
                app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
                if type(body.get("expected_revision")) is not int or body["expected_revision"]!=app["draft_revision"]:return self.respond(409,{"error":"Draft changed; reload version history"})
                row=c.execute("SELECT schema FROM versions WHERE app_id=? AND version=?",(ident,target)).fetchone()
                if not row:return self.respond(404,{"error":"Published version not found"})
                schema=json.loads(row["schema"])
                # Validate current dependency configuration without expanding the historical
                # published grid projection or modifying the original immutable snapshot.
                check_bindings(c,validate_schema(schema),publishing=True)
                version=app["published"]+1;revision=app["draft_revision"]+1
                c.execute("INSERT INTO versions VALUES(?,?,?)",(ident,version,row["schema"]))
                c.execute("UPDATE apps SET name=?,draft=?,published=?,draft_revision=? WHERE id=?",(schema["name"],row["schema"],version,revision,ident));c.commit()
                return self.respond(200,{"version":version,"revision":revision,"restored_from":target})
            if method=="POST" and action in (None,"publish"):
                body=self.body()
                c.execute("BEGIN IMMEDIATE")
                app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
                if type(body.get("expected_revision")) is not int:return self.respond(400,{"error":"expected_revision is required; reload the designer"})
                if body["expected_revision"]!=app["draft_revision"]:return self.respond(409,{"error":"Draft changed in another session; reopen it before saving"})
                schema=validate_schema(body) if action is None else json.loads(app["draft"])
                publish=action=="publish" or body.get("publish") is True
                check_bindings(c,schema,publishing=publish)
                version=app["published"];revision=app["draft_revision"]+1
                encoded=json.dumps(schema)
                if publish:
                    version+=1
                    c.execute("INSERT INTO versions VALUES(?,?,?)",(ident,version,encoded))
                c.execute("UPDATE apps SET name=?,draft=?,published=?,draft_revision=? WHERE id=?",(schema["name"],encoded,version,revision,ident))
                c.commit()
                return self.respond(200,{"ok":True,"version":version,"revision":revision})
            if method=="GET" and action=="submissions":
                rows=c.execute("SELECT s.*, sr.record_id FROM submissions s LEFT JOIN submission_records sr ON s.id=sr.submission_id WHERE s.app_id=? ORDER BY s.rowid DESC LIMIT 100",(ident,))
                return self.respond(200,[{"id":r["id"],"version":r["version"],"created":r["created"],"delivery":r["delivery"],"record_id":r["record_id"],"values":json.loads(r["values_json"])} for r in rows])
            if not app["published"]: return self.respond(409,{"error":"Publish application first"})
            version=app["published"]
            schema=json.loads(c.execute("SELECT schema FROM versions WHERE app_id=? AND version=?",(ident,version)).fetchone()["schema"])
            if method=="GET" and action=="runtime": return self.respond(200,{"version":version,"schema":schema})
            if method=="POST" and action=="widget":
                body=self.body()
                if type(body.get("version")) is not int or body["version"]!=version:return self.respond(409,{"error":"Published version changed; reopen runtime"})
                node=next((n for n in all_nodes(schema) if n["id"]==body.get("node_id")),None)
                if not node: return self.respond(404,{"error":"Widget not found"})
                kind=node["type"]
                if kind in ("live_metric","bar_chart"):
                    table=get_table(c,node["table_id"])
                    if not table:raise ValueError("Table not configured")
                    return self.respond(200,analytics.run(c,table,kind,node))
                if kind=="data_table":
                    table=get_table(c,node["table_id"])
                    if not table:raise ValueError("Table not configured")
                    return self.respond(200,data_query.published_projection(table,list_records(c,node["table_id"],0),node))
                if kind=="api_result":
                    op=get_operation(c,node["operation_id"])
                    if not op or op["method"]!="GET":raise ValueError("Read-only operation required")
                    bindings=node.get("parameter_bindings",{});raw=body.get("parameters",{})
                    if not isinstance(raw,dict) or set(raw)-set(bindings.values()):raise ValueError("Unexpected widget parameters")
                    fields={f["id"]:f for f in input_fields(schema)}
                    query={key:validate_field(fields[field],raw.get(field,default_value(fields[field]["type"]))) for key,field in bindings.items()}
                    r=api_designer.execute(op,None,API_ORIGINS,rest_tokens(c),query=query)
                    if not r["ok"]:raise ValueError("API returned HTTP "+str(r["status"]))
                    data=r["data"]
                    for key in node.get("data_path","").split(".") if node.get("data_path") else []:
                        if isinstance(data,dict) and key in data:data=data[key]
                        elif isinstance(data,list) and key.isdecimal() and int(key)<len(data):data=data[int(key)]
                        else:raise ValueError("JSON data path not found")
                    return self.respond(200,{"data":data})
                if kind=="sap_result":
                    service=sap_service(c,node["service"])
                    if not service:raise ValueError("SAP service not configured")
                    return self.respond(200,sap_connector.read(service,node["entity"],50))
                return self.respond(400,{"error":"Not a data widget"})
            if method=="POST" and action=="submit":
                c.execute("BEGIN IMMEDIATE")
                if not identity.permitted(c,self.actor,ident):return self.respond(404,{"error":"Application not found"})
                latest=c.execute("SELECT published FROM apps WHERE id=?",(ident,)).fetchone()[0]
                b=self.body()
                rid,digest,replayed=offline_sync.request(c,self.actor["id"],ident,b)
                if replayed is not None:return self.respond(200,replayed)
                if type(b.get("version")) is not int or b["version"]!=version or latest!=version: return self.respond(409,{"error":"Published version changed; reopen runtime"})
                if not list(input_fields(schema)) and any(n["type"] in ("sap_result","api_result","data_table","live_metric","bar_chart") for n in all_nodes(schema)):
                    return self.respond(400,{"error":"Read-only data views cannot submit records"})
                values=validate_values(schema,b.get("values"))
                record_id=None
                binding=schema.get("data_binding")
                if binding:
                    table=get_table(c,binding["table_id"])
                    if not table: raise ValueError("Binding table not found")
                    record_id=insert_record(c,table,{column:values[field] for field,column in binding["mapping"].items()})
                submission=secrets.token_hex(16)
                should_queue=schema["workflow"] and business_rules.evaluate(schema.get("rules",[]),values)["workflow"]
                state="not_configured" if should_queue else "skipped" if schema["workflow"] else "disabled"
                job_id=None
                c.execute("INSERT INTO submissions(id,app_id,version,values_json,delivery) VALUES(?,?,?,?,?)",(submission,ident,version,json.dumps(values),state))
                if record_id: c.execute("INSERT INTO submission_records VALUES(?,?)",(submission,record_id))
                if should_queue:
                    state,job_id=automation.enqueue(c,submission,schema.get("workflow_target","default"),workflow_targets(c))
                    c.execute("UPDATE submissions SET delivery=? WHERE id=?",(state,submission))
                offline_sync.record(c,rid,self.actor["id"],ident,digest,{"id":submission,"delivery":state,"record_id":record_id,"job_id":job_id})
                c.commit()
            else: return self.respond(404,{"error":"Not found"})
        return self.respond(201,{"id":submission,"delivery":state,"record_id":record_id,"job_id":job_id})

if __name__=="__main__":
    if len(PASSWORD)<12 or PASSWORD=="change-me-before-start": raise SystemExit("Set a unique NGEP_ADMIN_PASSWORD of at least 12 characters")
    if HOOK and (urlsplit(HOOK).scheme not in ("http","https") or not urlsplit(HOOK).hostname): raise SystemExit("Invalid N8N_WEBHOOK_URL")
    context=tls_context()
    with database.maintenance_guard(DB,PG_DSN,PG_SCHEMA) as guard:
        if not PG_DSN:database.require_sqlite(DB)
        initialize()
        if sap_demo.ALIAS in SAP_SERVICES:raise SystemExit("Reserved SAP simulator service alias")
        if os.getenv("NGEP_SAP_DEMO","false").lower()=="true":
            demo_server,DEMO_SERVICE=sap_demo.start()
        if guard:
            def lock_watch():
                while True:
                    time.sleep(3)
                    try:guard.raw.execute("SELECT 1")
                    except Exception:
                        print("PostgreSQL instance lock connection lost; stopping NGEP",flush=True)
                        os._exit(1)
            threading.Thread(target=lock_watch,daemon=True,name="database-lock-watch").start()
        threading.Thread(target=workflow_runs.worker,args=(db,),daemon=True,name="native-workflow-worker").start()
        threading.Thread(target=automation.worker,args=(db,workflow_targets),daemon=True,name="automation-worker").start()
        BoundedServer(("0.0.0.0",int(os.getenv("PORT","8080"))),Handler,context).serve_forever()
