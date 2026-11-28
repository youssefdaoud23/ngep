"""Local identity and explicit published-app grants. Single workspace."""
import hashlib,hmac,re,secrets
ROLES={"admin","developer","user"}
USERNAME=re.compile(r"[a-zA-Z0-9_.@-]{1,100}")
ITERATIONS=600000
def username(value):
    if not isinstance(value,str) or not USERNAME.fullmatch(value):raise ValueError("Invalid username")
    return value.lower()
def password_hash(password):
    if not isinstance(password,str) or not 12<=len(password)<=256:raise ValueError("Password must be 12–256 characters")
    salt=secrets.token_bytes(16)
    return salt.hex()+":"+hashlib.pbkdf2_hmac("sha256",password.encode(),salt,ITERATIONS).hex()
def verify(password,encoded):
    if not isinstance(password,str) or len(password)>256:return False
    salt,digest=encoded.split(":")
    actual=hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),ITERATIONS).hex()
    return hmac.compare_digest(actual,digest)
DUMMY="00"*16+":"+"00"*32
def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','developer','user')), enabled INTEGER NOT NULL DEFAULT 1, revision INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS app_grants(user_id TEXT NOT NULL REFERENCES users(id), app_id TEXT NOT NULL REFERENCES apps(id), PRIMARY KEY(user_id,app_id));
    CREATE TABLE IF NOT EXISTS audit_events(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, actor TEXT NOT NULL, role TEXT NOT NULL, action TEXT NOT NULL, status INTEGER NOT NULL, peer TEXT NOT NULL);
    """)
def authenticate(c,name,password,root_user,root_password):
    if not isinstance(name,str) or not isinstance(password,str) or len(name)>100 or len(password)>256:return None
    if name.lower()==root_user.lower():
        if hmac.compare_digest(password.encode(),root_password.encode()):return {"id":"root","username":root_user,"role":"admin","revision":0}
        return None
    row=c.execute("SELECT * FROM users WHERE username=?",(name.lower(),)).fetchone()
    valid=verify(password,row["password_hash"] if row else DUMMY)
    if not row or not valid or not row["enabled"]:return None
    return principal(row)
def principal(r):return {k:r[k] for k in ("id","username","role","revision")}
def refresh(c,ident,revision,root_user):
    if ident=="root":return {"id":"root","username":root_user,"role":"admin","revision":0}
    row=c.execute("SELECT * FROM users WHERE id=?",(ident,)).fetchone()
    if not row or not row["enabled"] or row["revision"]!=revision:return None
    return principal(row)
def users(c,root_user):
    result=[{"id":"root","username":root_user,"role":"admin","enabled":True,"revision":0,"grants":[],"bootstrap":True}]
    for r in c.execute("SELECT id,username,role,enabled,revision,created FROM users ORDER BY username"):
        result.append({**dict(r),"enabled":bool(r["enabled"]),"grants":[x[0] for x in c.execute("SELECT app_id FROM app_grants WHERE user_id=? ORDER BY app_id",(r["id"],))]})
    return result
def create(c,body,root_user):
    name=username(body.get("username"));role=body.get("role")
    if not isinstance(role,str) or role not in ROLES:raise ValueError("Invalid role")
    if name==root_user.lower():raise ValueError("Reserved bootstrap username")
    if c.execute("SELECT 1 FROM users WHERE username=?",(name,)).fetchone():raise ValueError("Username already exists")
    if c.execute("SELECT count(*) FROM users").fetchone()[0]>=200:raise ValueError("Maximum 200 managed accounts")
    encoded=password_hash(body.get("password"));ident=secrets.token_hex(12)
    c.execute("INSERT INTO users(id,username,password_hash,role) VALUES(?,?,?,?)",(ident,name,encoded,role))
    return ident
def update(c,ident,body,actor):
    if ident==actor:raise ValueError("Cannot modify your own account here")
    row=c.execute("SELECT * FROM users WHERE id=?",(ident,)).fetchone()
    if not row:raise ValueError("User not found")
    if type(body.get("revision")) is not int or body["revision"]!=row["revision"]:raise ValueError("Account changed; reload")
    role=body.get("role");enabled=body.get("enabled");grants=body.get("grants")
    if not isinstance(role,str) or role not in ROLES or type(enabled) is not bool:raise ValueError("Invalid account settings")
    if not isinstance(grants,list) or len(grants)>500 or any(not isinstance(x,str) or not re.fullmatch(r"[a-f0-9]{24}",x) for x in grants) or len(set(grants))!=len(grants):raise ValueError("Invalid app assignments")
    if role!="user" and grants:raise ValueError("App assignments apply only to runtime users")
    for app_id in grants:
        if not c.execute("SELECT 1 FROM apps WHERE id=? AND published>0",(app_id,)).fetchone():raise ValueError("Assign only published applications")
    encoded=password_hash(body["password"]) if body.get("password") else row["password_hash"]
    c.execute("UPDATE users SET role=?,enabled=?,password_hash=?,revision=revision+1 WHERE id=?",(role,int(enabled),encoded,ident))
    c.execute("DELETE FROM app_grants WHERE user_id=?",(ident,))
    c.executemany("INSERT INTO app_grants VALUES(?,?)",[(ident,x) for x in grants])
def permitted(c,actor,app_id):
    return actor["role"]!="user" or c.execute("SELECT 1 FROM app_grants WHERE user_id=? AND app_id=?",(actor["id"],app_id)).fetchone() is not None
def allowed_route(role,method,path):
    if role=="admin":return True
    if path.startswith("/api/admin/"):return False
    if path in ("/api/session","/api/logout","/api/account/password"):return True
    if role=="developer":return True
    if role!="user":return False
    if method=="GET" and path in ("/api/apps","/api/launchpad"):return True
    if method=="POST" and re.fullmatch(r"/api/launchpad/[a-f0-9]{24}/favorite",path):return True
    return bool(re.fullmatch(r"/api/apps/[a-f0-9]{24}/"+("runtime" if method=="GET" else "(?:submit|widget)"),path))
def audit(c,actor,role,method,path,status,peer):
    # Only fixed route patterns; never store query strings, body, auth headers or arbitrary path segments.
    if re.fullmatch(r"/api/admin/providers/[a-zA-Z0-9_-]{1,64}/(?:test|remove)",path):path="/api/admin/providers/"+path.rsplit("/",1)[-1]
    if not re.fullmatch(r"/api/(?:login|logout|oidc/(?:status|start|callback)|account/password|session|admin/(?:users(?:/[a-f0-9]{24})?|audit|credentials|diagnostics|sap-demo/(?:preview|write|history)|agents(?:/[a-f0-9]{24}/revoke)?|providers(?:/(?:test|remove))?)|agent/apps(?:/[a-f0-9]{24}/(?:draft|proposal))?|agent-proposals(?:/[a-f0-9]{24})?|launchpad(?:/[a-f0-9]{24}/favorite)?|migration/(?:analyze|create)|samples|blocks(?:/[a-f0-9]{24}/(?:versions|instantiate))?|packages/import|apps(?:/[a-f0-9]{24}(?:/(?:publish|runtime|submit|submissions|widget|versions|package|rollback))?)?|tables(?:/[a-f0-9]{24}(?:/analytics|/query|/schema|/records(?:/[a-f0-9]{32}(?:/archive)?)?)?)?|connections(?:/config|/[a-f0-9]{24}(?:/run)?)?|automation/(?:workflows(?:/[a-f0-9]{24}(?:/(?:publish|versions|simulate|runs))?)?|runs(?:/[a-f0-9]{32})?|simulate|targets|jobs(?:/[a-f0-9]{32}(?:/retry)?)?)|ai/(?:config|generate|create)|sap/services(?:/[a-zA-Z0-9_-]{1,64}/(?:metadata|read))?)",path):path="/api/unknown"
    if path.startswith("/api/sap/services/"):path="/api/sap/services/:alias/"+path.rsplit("/",1)[-1]
    c.execute("INSERT INTO audit_events(actor,role,action,status,peer) VALUES(?,?,?,?,?)",(actor,role,method+" "+path,status,peer))
def list_audit(c,offset):
    rows=c.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT 101 OFFSET ?",(offset,)).fetchall()
    return {"events":[dict(r) for r in rows[:100]],"has_more":len(rows)>100}
