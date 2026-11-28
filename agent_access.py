"""Scoped, expiring MCP bearer credentials and human-reviewed draft proposals."""
import hashlib,hmac,json,re,secrets,time
ID=re.compile(r"[a-f0-9]{24}")
TOKEN=re.compile(r"ngep_[A-Za-z0-9_-]{43}")
def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS agent_keys(id TEXT PRIMARY KEY, label TEXT NOT NULL, digest TEXT NOT NULL UNIQUE, mode TEXT NOT NULL CHECK(mode IN ('read','propose')), expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS agent_grants(key_id TEXT NOT NULL REFERENCES agent_keys(id), app_id TEXT NOT NULL REFERENCES apps(id), PRIMARY KEY(key_id,app_id));
    CREATE TABLE IF NOT EXISTS agent_proposals(id TEXT PRIMARY KEY, key_id TEXT NOT NULL REFERENCES agent_keys(id), app_id TEXT NOT NULL REFERENCES apps(id), revision INTEGER NOT NULL, schema TEXT NOT NULL, summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')), created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reviewer TEXT, reviewed TEXT);
    CREATE INDEX IF NOT EXISTS agent_proposal_status ON agent_proposals(status,created);
    """)
def digest(token):return hashlib.sha256(token.encode("ascii")).hexdigest()
def authenticate(c,header):
    if not isinstance(header,str) or not header.startswith("Bearer "):return None
    token=header[7:]
    if not TOKEN.fullmatch(token):return None
    row=c.execute("SELECT id,label,mode FROM agent_keys WHERE digest=? AND revoked=0 AND expires>?",(digest(token),int(time.time()))).fetchone()
    return dict(row) if row else None
def issue(c,body):
    label=body.get("label");mode=body.get("mode");days=body.get("days");apps=body.get("apps")
    if not isinstance(label,str) or not label.strip() or len(label)>100:raise ValueError("Enter a credential label")
    if mode not in ("read","propose") or type(days) is not int or not 1<=days<=30:raise ValueError("Select mode and expiry (1–30 days)")
    if not isinstance(apps,list) or not 1<=len(apps)<=50 or any(not isinstance(a,str) or not ID.fullmatch(a) for a in apps) or len(set(apps))!=len(apps):raise ValueError("Select 1–50 existing applications")
    if any(not c.execute("SELECT 1 FROM apps WHERE id=?",(a,)).fetchone() for a in apps):raise ValueError("Application not found")
    if c.execute("SELECT count(*) FROM agent_keys WHERE revoked=0 AND expires>?",(int(time.time()),)).fetchone()[0]>=100:raise ValueError("Maximum 100 active credentials")
    token="ngep_"+secrets.token_urlsafe(32);ident=secrets.token_hex(12)
    expires=int(time.time())+days*86400
    c.execute("INSERT INTO agent_keys(id,label,digest,mode,expires) VALUES(?,?,?,?,?)",(ident,label.strip(),digest(token),mode,expires))
    c.executemany("INSERT INTO agent_grants VALUES(?,?)",[(ident,a) for a in apps])
    return {"id":ident,"token":token,"expires":expires}
def keys(c):
    rows=c.execute("SELECT id,label,mode,expires,revoked,created FROM agent_keys ORDER BY created DESC,id DESC LIMIT 500").fetchall()
    return [{**dict(r),"apps":[a[0] for a in c.execute("SELECT app_id FROM agent_grants WHERE key_id=? ORDER BY app_id",(r["id"],))]} for r in rows]
def allowed(c,actor,app_id):
    return c.execute("SELECT 1 FROM agent_grants WHERE key_id=? AND app_id=?",(actor["id"],app_id)).fetchone() is not None
def apps(c,actor):
    return [dict(r) for r in c.execute("SELECT a.id,a.name,a.published,a.draft_revision AS revision FROM apps a JOIN agent_grants g ON g.app_id=a.id WHERE g.key_id=? ORDER BY a.name,a.id",(actor["id"],))]
def protected(schema):
    # Agents may edit layout and logic, but not create/redirect integrations or change data mappings.
    nodes={}
    def walk(items):
        for n in items:
            kind=n["type"]
            if kind in ("api_result","sap_result","data_table","live_metric","bar_chart"):
                nodes[n["id"]]={k:v for k,v in n.items() if k in ("type","table_id","operation_id","data_path","parameter_bindings","service","entity","aggregation","value_column","group_by")}
            walk(n.get("children",[]))
    for page in schema.get("pages",[]):walk(page["children"])
    return {"nodes":nodes,"data_binding":schema.get("data_binding"),"workflow":schema.get("workflow",False),"workflow_target":schema.get("workflow_target"),"workflow_rules":[r for r in schema.get("rules",[]) if r["effect"]=="workflow_when"]}
def proposal(c,actor,app,body,validate_schema,check_bindings):
    if actor["mode"]!="propose":raise PermissionError("Read-only credential")
    if body.get("confirm") is not True:raise ValueError("Confirm proposal creation")
    revision=body.get("expected_revision")
    if type(revision) is not int or revision!=app["draft_revision"]:raise ValueError("Draft changed; reload before proposing")
    summary=body.get("summary")
    if not isinstance(summary,str) or not summary.strip() or len(summary)>1000:raise ValueError("Provide a proposal summary")
    schema=validate_schema(body.get("schema"))
    if protected(schema)!=protected(json.loads(app["draft"])):raise ValueError("Agent cannot change integration bindings or workflow configuration")
    check_bindings(c,schema)
    if c.execute("SELECT count(*) FROM agent_proposals WHERE status='pending' AND key_id=?",(actor["id"],)).fetchone()[0]>=20:raise ValueError("Review pending proposals first")
    if c.execute("SELECT count(*) FROM agent_proposals WHERE status='pending'").fetchone()[0]>=200:raise ValueError("Review pending proposals first")
    ident=secrets.token_hex(12)
    c.execute("INSERT INTO agent_proposals(id,key_id,app_id,revision,schema,summary) VALUES(?,?,?,?,?,?)",(ident,actor["id"],app["id"],revision,json.dumps(schema),summary.strip()))
    return ident
def list_proposals(c,offset=0):
    rows=c.execute("""SELECT p.id,p.app_id,p.revision,p.summary,p.status,p.created,p.reviewed,p.reviewer,k.label AS agent,a.name AS app_name FROM agent_proposals p JOIN agent_keys k ON k.id=p.key_id JOIN apps a ON a.id=p.app_id ORDER BY (p.status='pending') DESC,p.created DESC,p.id DESC LIMIT 51 OFFSET ?""",(offset,)).fetchall()
    return {"proposals":[dict(r) for r in rows[:50]],"has_more":len(rows)>50}
def detail(c,ident):
    row=c.execute("""SELECT p.*,a.draft AS current_draft,a.draft_revision AS current_revision,k.label AS agent,a.name AS app_name,k.revoked,k.expires FROM agent_proposals p JOIN apps a ON a.id=p.app_id JOIN agent_keys k ON k.id=p.key_id WHERE p.id=?""",(ident,)).fetchone()
    if not row:return None
    return {"id":row["id"],"app_id":row["app_id"],"app_name":row["app_name"],"revision":row["revision"],"current_revision":row["current_revision"],"schema":json.loads(row["schema"]),"current_draft":json.loads(row["current_draft"]),"summary":row["summary"],"status":row["status"],"agent":row["agent"],"credential_active":not row["revoked"] and row["expires"]>int(time.time())}
def review(c,ident,actor,body,validate_schema,check_bindings):
    p=detail(c,ident)
    if not p:return None
    if p["status"]!="pending":raise ValueError("Proposal already reviewed")
    action=body.get("action")
    if body.get("confirm") is not True or action not in ("accept","reject"):raise ValueError("Confirm review decision")
    if action=="accept":
        if not p["credential_active"]:raise ValueError("Agent credential expired or revoked; reject this proposal")
        if p["revision"]!=p["current_revision"]:raise ValueError("Draft changed; request a new proposal")
        schema=validate_schema(p["schema"])
        if protected(schema)!=protected(p["current_draft"]):raise ValueError("Integration configuration changed")
        check_bindings(c,schema)
        c.execute("UPDATE apps SET name=?,draft=?,draft_revision=draft_revision+1 WHERE id=?",(schema["name"],json.dumps(schema),p["app_id"]))
    c.execute("UPDATE agent_proposals SET status=?,reviewer=?,reviewed=CURRENT_TIMESTAMP WHERE id=?",("accepted" if action=="accept" else "rejected",actor,ident))
    return True
