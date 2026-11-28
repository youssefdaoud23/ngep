import os, json, sqlite3, secrets, time, hmac, threading, re, ipaddress, datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from contextlib import contextmanager

DB = os.getenv("DXP_DB", "studio.db")
USER = os.getenv("DXP_ADMIN_USER", "admin")
PASSWORD = os.getenv("DXP_ADMIN_PASSWORD", "")
SECURE = os.getenv("DXP_SECURE_COOKIE", "false").lower() == "true"
HOOK = os.getenv("N8N_WEBHOOK_URL", "")
TOKEN = os.getenv("N8N_WEBHOOK_TOKEN", "")
WEB = Path(__file__).parent / "web"
SESSIONS, ATTEMPTS = {}, {}
LOCK = threading.Lock()
LEGACY_TYPES = {"text", "textarea", "number", "checkbox", "heading"}
INPUT_TYPES = {"text", "textarea", "number", "checkbox", "email", "date", "select"}
STATIC_TYPES = {"heading", "paragraph", "divider"}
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
        if not entry: raise ValueError("DXP_ALLOWED_NETWORKS requires comma-separated private IPv4 CIDRs")
        network = ipaddress.IPv4Network(entry, strict=True)
        if not any(network.subnet_of(private) for private in PRIVATE_RANGES) and network != networks[0]:
            raise ValueError("DXP_ALLOWED_NETWORKS accepts only RFC1918 subnets or 127.0.0.1/32")
        networks.append(network)
    return tuple(networks)

def allowed_peer(peer, networks):
    try:
        address = ipaddress.IPv4Address(peer)
    except ValueError:
        return False
    return any(address in network for network in networks)

try:
    ALLOWED_NETWORKS = parse_allowed_networks(os.getenv("DXP_ALLOWED_NETWORKS", DEFAULT_NETWORKS))
except ValueError as exc:
    raise SystemExit("Invalid DXP_ALLOWED_NETWORKS: "+str(exc))


@contextmanager
def db():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()

def initialize():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS apps(id TEXT PRIMARY KEY, name TEXT NOT NULL, draft TEXT NOT NULL, published INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS versions(app_id TEXT NOT NULL REFERENCES apps(id), version INTEGER NOT NULL, schema TEXT NOT NULL, PRIMARY KEY(app_id,version));
        CREATE TABLE IF NOT EXISTS submissions(id TEXT PRIMARY KEY, app_id TEXT NOT NULL, version INTEGER NOT NULL, values_json TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, delivery TEXT NOT NULL, FOREIGN KEY(app_id,version) REFERENCES versions(app_id,version));
        """)

def validate_schema(value):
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
        if kind in INPUT_TYPES:
            clean["help"]=text(f.get("help",""),300,"help",True)
            if kind in {"text","textarea","email","number"}:
                clean["placeholder"]=text(f.get("placeholder",""),160,"placeholder",True)
        if kind=="select":
            options=f.get("options")
            if not isinstance(options,list) or not 1<=len(options)<=50: raise ValueError("Select requires 1–50 options")
            clean["options"]=[text(v,100,"option") for v in options]
            if len(set(clean["options"]))!=len(options): raise ValueError("Duplicate select option")
        if kind=="paragraph":
            clean["content"]=text(f.get("content",""),2000,"paragraph",True)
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
        clean.append({"id":ident,"label":label,"children":[node(f,1) for f in children]})
    return {**base,"schema_version":2,"pages":clean}

def input_fields(schema):
    def visit(nodes):
        for f in nodes:
            if f["type"] in INPUT_TYPES: yield f
            elif f["type"] in CONTAINER_TYPES: yield from visit(f["children"])
    if "pages" in schema:
        for page in schema["pages"]: yield from visit(page["children"])
    else:
        yield from visit(schema["fields"])

def validate_values(schema, values):
    if not isinstance(values,dict): raise ValueError("Invalid submission")
    out = {}
    fields = {f["id"]:f for f in input_fields(schema)}
    if set(values)-set(fields): raise ValueError("Unknown field")
    for key,f in fields.items():
        kind=f["type"]
        v = values.get(key, False if kind=="checkbox" else "")
        if kind=="checkbox":
            if type(v) is not bool: raise ValueError("Invalid checkbox")
            if f["required"] and not v: raise ValueError(f["label"]+" is required")
        elif kind=="number":
            if v != "" and (type(v) not in (float,int) or not -1e15 <= v <= 1e15): raise ValueError("Invalid number")
            if f["required"] and v=="": raise ValueError(f["label"]+" is required")
        else:
            if not isinstance(v,str) or len(v)>10000: raise ValueError("Invalid text")
            if f["required"] and not v.strip(): raise ValueError(f["label"]+" is required")
            if v and kind=="select" and v not in f["options"]: raise ValueError("Invalid select option")
            if v and kind=="email" and (len(v)>254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",v)): raise ValueError("Invalid email")
            if v and kind=="date":
                try:
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",v): raise ValueError()
                    datetime.date.fromisoformat(v)
                except ValueError: raise ValueError("Invalid date")
        out[key]=v
    return out

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def deliver(payload):
    if not HOOK: return "not_configured"
    try:
        headers={"Content-Type":"application/json"}
        if TOKEN: headers["Authorization"]="Bearer "+TOKEN
        req=Request(HOOK,data=json.dumps(payload).encode(),headers=headers,method="POST")
        with build_opener(NoRedirect).open(req,timeout=8) as res:
            return "delivered" if 200<=res.status<300 else "failed"
    except Exception:
        return "failed"

class Handler(BaseHTTPRequestHandler):
    server_version = "DXP"
    def respond(self,status,data,ctype="application/json",cookie=None):
        if ctype=="application/json": data=json.dumps(data,allow_nan=False).encode()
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

    def body(self):
        if self.headers.get_content_type()!="application/json": raise ValueError("Expected JSON")
        n=int(self.headers.get("Content-Length","0"))
        if not 0<n<=262144: raise ValueError("Invalid body size")
        v=json.loads(self.rfile.read(n),parse_constant=lambda x: (_ for _ in ()).throw(ValueError("Invalid number")))
        if not isinstance(v,dict): raise ValueError("Expected object")
        return v

    def session(self):
        from http.cookies import SimpleCookie, CookieError
        try:
            cookie=SimpleCookie(self.headers.get("Cookie",""))
            sid=cookie["dxp"].value if "dxp" in cookie else ""
        except CookieError: return "",None
        with LOCK:
            item=SESSIONS.get(sid)
            if item and item[1]<=time.time():
                SESSIONS.pop(sid,None)
                item=None
        return sid,item

    def cookie(self,sid,age):
        return "dxp="+sid+"; Path=/; HttpOnly; SameSite=Strict; Max-Age="+str(age)+("; Secure" if SECURE else "")

    def do_GET(self): self.dispatch("GET")
    def do_POST(self): self.dispatch("POST")

    def dispatch(self,method):
        if not allowed_peer(self.client_address[0], ALLOWED_NETWORKS) or any(h in self.headers for h in PROXY_HEADERS):
            self.close_connection = True
            return self.respond(403,{"error":"Direct access from an allowed private network is required"})
        try: self.route(method,urlsplit(self.path).path)
        except (ValueError,TypeError,OverflowError) as exc: self.respond(400,{"error":str(exc)})
        except Exception:
            self.log_error("Unhandled request failure")
            self.respond(500,{"error":"Internal server error"})

    def route(self,method,path):
        if method=="GET":
            if path=="/health": return self.respond(200,{"status":"ok"})
            assets={"/":("index.html","text/html; charset=utf-8"),"/studio.js":("studio.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if path in assets:
                file,ctype=assets[path]
                return self.respond(200,(WEB/file).read_bytes(),ctype)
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
            if not isinstance(u,str) or not isinstance(p,str) or not (hmac.compare_digest(u.encode(),USER.encode()) and hmac.compare_digest(p.encode(),PASSWORD.encode())):
                return self.respond(401,{"error":"Invalid credentials"})
            sid,csrf=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
            with LOCK:
                for key,(_,until) in list(SESSIONS.items()):
                    if until<=now: SESSIONS.pop(key,None)
                SESSIONS[sid]=(csrf,now+28800)
                ATTEMPTS.pop(ip,None)
            return self.respond(200,{"csrf":csrf},cookie=self.cookie(sid,28800))
        sid,session=self.session()
        if not session: return self.respond(401,{"error":"Sign in required"})
        if method=="GET" and path=="/api/session": return self.respond(200,{"csrf":session[0],"user":USER})
        if method=="POST" and not hmac.compare_digest(self.headers.get("X-CSRF-Token","").encode(),session[0].encode()):
            return self.respond(403,{"error":"Invalid CSRF token"})
        if method=="POST" and path=="/api/logout":
            with LOCK: SESSIONS.pop(sid,None)
            return self.respond(200,{"ok":True},cookie=self.cookie("",0))
        if path=="/api/apps":
            with db() as c:
                if method=="GET": return self.respond(200,[dict(r) for r in c.execute("SELECT id,name,published FROM apps ORDER BY name,id")])
                schema=validate_schema(self.body()); ident=secrets.token_hex(12)
                c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
            return self.respond(201,{"id":ident})
        match=re.fullmatch(r"/api/apps/([a-f0-9]{24})(?:/(publish|runtime|submit|submissions))?",path)
        if not match: return self.respond(404,{"error":"Not found"})
        ident,action=match.groups()
        with db() as c:
            app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
            if not app: return self.respond(404,{"error":"Application not found"})
            if method=="GET" and action is None: return self.respond(200,{"id":ident,"draft":json.loads(app["draft"]),"published":app["published"]})
            if method=="POST" and action is None:
                schema=validate_schema(self.body())
                c.execute("UPDATE apps SET name=?,draft=? WHERE id=?",(schema["name"],json.dumps(schema),ident))
                c.commit()
                return self.respond(200,{"ok":True})
            if method=="POST" and action=="publish":
                c.execute("BEGIN IMMEDIATE")
                app=c.execute("SELECT * FROM apps WHERE id=?",(ident,)).fetchone()
                version=app["published"]+1
                c.execute("INSERT INTO versions VALUES(?,?,?)",(ident,version,app["draft"]))
                c.execute("UPDATE apps SET published=? WHERE id=?",(version,ident))
                c.commit()
                return self.respond(200,{"version":version})
            if method=="GET" and action=="submissions":
                rows=c.execute("SELECT * FROM submissions WHERE app_id=? ORDER BY rowid DESC LIMIT 100",(ident,))
                return self.respond(200,[{"id":r["id"],"version":r["version"],"created":r["created"],"delivery":r["delivery"],"values":json.loads(r["values_json"])} for r in rows])
            if not app["published"]: return self.respond(409,{"error":"Publish application first"})
            version=app["published"]
            schema=json.loads(c.execute("SELECT schema FROM versions WHERE app_id=? AND version=?",(ident,version)).fetchone()["schema"])
            if method=="GET" and action=="runtime": return self.respond(200,{"version":version,"schema":schema})
            if method=="POST" and action=="submit":
                c.execute("BEGIN IMMEDIATE")
                latest=c.execute("SELECT published FROM apps WHERE id=?",(ident,)).fetchone()[0]
                b=self.body()
                if type(b.get("version")) is not int or b["version"]!=version or latest!=version: return self.respond(409,{"error":"Published version changed; reopen runtime"})
                values=validate_values(schema,b.get("values"))
                submission=secrets.token_hex(16)
                state="pending" if schema["workflow"] else "disabled"
                c.execute("INSERT INTO submissions(id,app_id,version,values_json,delivery) VALUES(?,?,?,?,?)",(submission,ident,version,json.dumps(values),state))
                c.commit()
            else: return self.respond(404,{"error":"Not found"})
        if state=="pending":
            state=deliver({"app_id":ident,"version":version,"submission_id":submission,"values":values})
            with db() as c: c.execute("UPDATE submissions SET delivery=? WHERE id=?",(state,submission))
        return self.respond(201,{"id":submission,"delivery":state})

if __name__=="__main__":
    if len(PASSWORD)<12 or PASSWORD=="change-me-before-start": raise SystemExit("Set a unique DXP_ADMIN_PASSWORD of at least 12 characters")
    if HOOK and (urlsplit(HOOK).scheme not in ("http","https") or not urlsplit(HOOK).hostname): raise SystemExit("Invalid N8N_WEBHOOK_URL")
    initialize()
    ThreadingHTTPServer(("0.0.0.0",int(os.getenv("PORT","8080"))),Handler).serve_forever()
