"""Idempotent authenticated form submission receipts; no client-side trust."""
import hashlib,hmac,json,re,secrets
REQUEST=re.compile(r"[a-f0-9]{32}")
def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS offline_instance(id INTEGER PRIMARY KEY CHECK(id=1),secret TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS submission_receipts(id TEXT PRIMARY KEY,actor TEXT NOT NULL,app_id TEXT NOT NULL REFERENCES apps(id),request_hash TEXT NOT NULL,submission_id TEXT NOT NULL UNIQUE REFERENCES submissions(id),result_json TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)
def ensure_instance(c):
    if not c.execute("SELECT 1 FROM offline_instance WHERE id=1").fetchone():c.execute("INSERT INTO offline_instance VALUES(1,?)",(secrets.token_hex(32),))
def scope(c,actor):
    r=c.execute("SELECT secret FROM offline_instance WHERE id=1").fetchone()
    if not r:raise RuntimeError("Offline instance identity unavailable")
    return hmac.new(r[0].encode(),actor.encode(),hashlib.sha256).hexdigest()
def request(c,actor,app_id,body):
    rid=body.get("request_id")
    if rid is None:
        if "offline_scope" in body:raise ValueError("Request ID required")
        return None,None,None
    if not isinstance(rid,str) or not REQUEST.fullmatch(rid):raise ValueError("Invalid submission request ID")
    owner=body.get("offline_scope")
    if not isinstance(owner,str) or not re.fullmatch(r"[a-f0-9]{64}",owner) or not hmac.compare_digest(owner,scope(c,actor)):raise ValueError("Queued submission belongs to a different account or server")
    digest=hashlib.sha256(json.dumps({"version":body.get("version"),"values":body.get("values")},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    old=c.execute("SELECT * FROM submission_receipts WHERE id=?",(rid,)).fetchone()
    if old:
        if old["actor"]!=actor or old["app_id"]!=app_id or old["request_hash"]!=digest:raise ValueError("Submission request ID already used with different data")
        return rid,digest,json.loads(old["result_json"])
    return rid,digest,None
def record(c,rid,actor,app_id,digest,result):
    if rid:c.execute("INSERT INTO submission_receipts(id,actor,app_id,request_hash,submission_id,result_json) VALUES(?,?,?,?,?,?)",(rid,actor,app_id,digest,result["id"],json.dumps(result)))
