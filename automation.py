"""Durable single-instance webhook outbox. Credentials remain in operator configuration."""
import hashlib, json, os, re, secrets, time, urllib.error
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

ALIAS = re.compile(r"[a-zA-Z0-9_-]{1,64}")
MAX_ATTEMPTS=10
AUTO_ATTEMPTS=3
BACKOFF=(5,30,120)

def configure():
    raw=json.loads(os.getenv("NGEP_N8N_TARGETS_JSON","{}") or "{}")
    if not isinstance(raw,dict) or len(raw)>50: raise ValueError("Invalid workflow target catalog")
    legacy=os.getenv("N8N_WEBHOOK_URL","")
    if legacy:
        if "default" in raw: raise ValueError("Configure default webhook only once")
        raw["default"]={"url":legacy,"token":os.getenv("N8N_WEBHOOK_TOKEN","")}
    out={}
    for alias,item in raw.items():
        if not ALIAS.fullmatch(alias) or not isinstance(item,dict): raise ValueError("Invalid workflow target")
        url,token=item.get("url"),item.get("token","")
        credential=item.get("credential_alias","")
        if not isinstance(credential,str) or (credential and not ALIAS.fullmatch(credential)) or (credential and token):raise ValueError("Invalid workflow credential alias")
        if not isinstance(url,str) or len(url)>2048 or any(ord(ch)<33 or ord(ch)>126 for ch in url): raise ValueError("Invalid webhook URL")
        p=urlsplit(url)
        if p.scheme not in ("http","https") or not p.hostname or p.username is not None or p.password is not None or p.fragment or (p.port is not None and not 1<=p.port<=65535): raise ValueError("Invalid webhook URL")
        if not isinstance(token,str) or len(token)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token): raise ValueError("Invalid webhook token")
        if (token or credential) and p.scheme!="https": raise ValueError("Workflow bearer tokens require HTTPS")
        out[alias]={"url":url,"token":token,"auto_retry":item.get("idempotent") is True,"credential_alias":credential}
    return out

def fingerprint(target):
    return hashlib.sha256(target["url"].encode()).hexdigest()

def initialize(c,recover=True):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS automation_jobs(
      id TEXT PRIMARY KEY, submission_id TEXT NOT NULL UNIQUE REFERENCES submissions(id),
      target TEXT NOT NULL, destination_hash TEXT NOT NULL, status TEXT NOT NULL,
      attempts INTEGER NOT NULL DEFAULT 0, next_at REAL NOT NULL,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      detail TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS automation_due ON automation_jobs(status,next_at);
    CREATE TABLE IF NOT EXISTS automation_attempts(
      job_id TEXT NOT NULL REFERENCES automation_jobs(id), number INTEGER NOT NULL,
      started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, finished TEXT,
      outcome TEXT NOT NULL DEFAULT 'running', detail TEXT NOT NULL DEFAULT '',
      PRIMARY KEY(job_id,number)
    );
    """)
    if not recover:return
    # Single instance: a request interrupted by process shutdown may have executed
    # upstream. Never replay it automatically even for idempotent targets.
    c.execute("UPDATE automation_attempts SET outcome='uncertain',detail='Process restarted during delivery',finished=CURRENT_TIMESTAMP WHERE outcome='running'")
    c.execute("UPDATE automation_jobs SET status='uncertain',detail='Process restarted during delivery',updated=CURRENT_TIMESTAMP WHERE status='running'")
    c.execute("UPDATE submissions SET delivery='uncertain' WHERE id IN (SELECT submission_id FROM automation_jobs WHERE status='uncertain') OR (delivery='pending' AND id NOT IN (SELECT submission_id FROM automation_jobs))")

def enqueue(c,submission_id,alias,targets):
    target=targets.get(alias)
    if not target: return "not_configured",None
    job=secrets.token_hex(16)
    c.execute("INSERT INTO automation_jobs(id,submission_id,target,destination_hash,status,next_at) VALUES(?,?,?,?,?,?)",
              (job,submission_id,alias,fingerprint(target),"queued",time.time()))
    return "queued",job

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def send(target,payload,job_id):
    headers={"Content-Type":"application/json","Idempotency-Key":job_id}
    if target["token"]: headers["Authorization"]="Bearer "+target["token"]
    req=Request(target["url"],data=json.dumps(payload,allow_nan=False).encode(),headers=headers,method="POST")
    try:
        with build_opener(ProxyHandler({}),NoRedirect).open(req,timeout=8) as res:
            if 200<=res.status<300: return "delivered","HTTP "+str(res.status)
            return "failed","HTTP "+str(res.status)
    except urllib.error.HTTPError as e:
        status=e.code
        e.close()
        return ("uncertain" if status>=500 or status in (408,429) else "failed"),"HTTP "+str(status)
    except Exception:
        return "uncertain","Connection failed or timed out; upstream execution unknown"

def claim(c,targets):
    c.execute("BEGIN IMMEDIATE")
    row=c.execute("""SELECT j.*,s.app_id,s.version,s.values_json FROM automation_jobs j
      JOIN submissions s ON s.id=j.submission_id
      WHERE j.status='queued' AND j.next_at<=? ORDER BY j.next_at,j.id LIMIT 1""",(time.time(),)).fetchone()
    if not row: return None
    j=dict(row);target=targets.get(j["target"])
    if not target or not target.get("credential_ready",True) or fingerprint(target)!=j["destination_hash"]:
        c.execute("UPDATE automation_jobs SET status='blocked',detail='Target unavailable or destination changed',updated=CURRENT_TIMESTAMP WHERE id=?",(j["id"],))
        c.execute("UPDATE submissions SET delivery='blocked' WHERE id=?",(j["submission_id"],))
        return None
    j["attempts"]+=1
    c.execute("UPDATE automation_jobs SET status='running',attempts=?,updated=CURRENT_TIMESTAMP WHERE id=?",(j["attempts"],j["id"]))
    c.execute("INSERT INTO automation_attempts(job_id,number) VALUES(?,?)",(j["id"],j["attempts"]))
    c.execute("UPDATE submissions SET delivery='running' WHERE id=?",(j["submission_id"],))
    return j

def finish(c,j,target,status,detail):
    c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE automation_attempts SET outcome=?,detail=?,finished=CURRENT_TIMESTAMP WHERE job_id=? AND number=?",(status,detail,j["id"],j["attempts"]))
    next_at=time.time()
    if status=="uncertain" and target["auto_retry"] and j["attempts"]<AUTO_ATTEMPTS:
        status="queued";next_at+=BACKOFF[j["attempts"]-1]
    c.execute("UPDATE automation_jobs SET status=?,detail=?,next_at=?,updated=CURRENT_TIMESTAMP WHERE id=?",(status,detail,next_at,j["id"]))
    c.execute("UPDATE submissions SET delivery=? WHERE id=?",(status,j["submission_id"]))

def run_one(db,targets):
    with db() as c:
        resolved=targets(c) if callable(targets) else targets
        j=claim(c,resolved)
    if not j:return False
    target=resolved[j["target"]]
    payload={"app_id":j["app_id"],"version":j["version"],"submission_id":j["submission_id"],"values":json.loads(j["values_json"])}
    status,detail=send(target,payload,j["id"])
    with db() as c: finish(c,j,target,status,detail)
    return True

def worker(db,targets):
    while True:
        try:
            if not run_one(db,targets): time.sleep(.5)
        except Exception:
            # Do not log payload, credentials or URL. A running job is left for
            # explicit recovery on restart rather than blindly sending twice.
            print("Automation worker encountered an internal error",flush=True)
            time.sleep(2)

def public_job(row):
    return {k:row[k] for k in ("id","submission_id","target","status","attempts","created","updated","detail","app_id","app_name")}

def list_jobs(c,offset=0):
    rows=c.execute("""SELECT j.*,s.app_id,a.name AS app_name FROM automation_jobs j
      JOIN submissions s ON s.id=j.submission_id JOIN apps a ON a.id=s.app_id
      ORDER BY j.created DESC,j.id DESC LIMIT 51 OFFSET ?""",(offset,)).fetchall()
    return {"jobs":[public_job(r) for r in rows[:50]],"has_more":len(rows)>50,"offset":offset}

def job_detail(c,ident):
    row=c.execute("""SELECT j.*,s.app_id,a.name AS app_name FROM automation_jobs j
      JOIN submissions s ON s.id=j.submission_id JOIN apps a ON a.id=s.app_id WHERE j.id=?""",(ident,)).fetchone()
    if not row:return None
    return {**public_job(row),"history":[dict(r) for r in c.execute("SELECT number,started,finished,outcome,detail FROM automation_attempts WHERE job_id=? ORDER BY number",(ident,))]}

def retry(c,ident,targets):
    c.execute("BEGIN IMMEDIATE")
    j=c.execute("SELECT * FROM automation_jobs WHERE id=?",(ident,)).fetchone()
    if not j:return None
    if j["status"] not in ("failed","uncertain","blocked") or j["attempts"]>=MAX_ATTEMPTS: raise ValueError("Job cannot be retried")
    target=targets.get(j["target"])
    if not target or not target.get("credential_ready",True) or fingerprint(target)!=j["destination_hash"]: raise ValueError("Restore the original target destination and credential before retrying")
    c.execute("UPDATE automation_jobs SET status='queued',next_at=?,detail='Manual retry requested',updated=CURRENT_TIMESTAMP WHERE id=?",(time.time(),ident))
    c.execute("UPDATE submissions SET delivery='queued' WHERE id=?",(j["submission_id"],))
    return True
