"""Durable pure workflow runs; never performs external actions."""
import hashlib
import json
import re
import secrets
import time

import native_workflow as engine
import workflow_store

MAX_ATTEMPTS=3
REQUEST_ID=re.compile(r"[a-f0-9]{32}")


def initialize(c,recover=True):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS native_workflow_runs(
      id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, version INTEGER NOT NULL,
      actor_id TEXT NOT NULL, request_id TEXT NOT NULL, input_hash TEXT NOT NULL,
      inputs TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
      attempts INTEGER NOT NULL DEFAULT 0, result TEXT,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(actor_id,request_id),
      FOREIGN KEY(workflow_id,version) REFERENCES native_workflow_versions(workflow_id,version)
    );
    CREATE INDEX IF NOT EXISTS native_runs_queue_idx ON native_workflow_runs(status,created,id);
    CREATE TABLE IF NOT EXISTS native_workflow_run_steps(
      run_id TEXT NOT NULL REFERENCES native_workflow_runs(id), step INTEGER NOT NULL,
      node TEXT NOT NULL, kind TEXT NOT NULL, outcome TEXT NOT NULL, next_node TEXT,
      PRIMARY KEY(run_id,step)
    );
    """)
    if recover:
        # Called only on startup under the existing single-instance guard.
        # Replay is safe ONLY because all currently supported nodes are pure.
        c.execute("UPDATE native_workflow_runs SET status='failed',result=?,updated=CURRENT_TIMESTAMP WHERE status='running' AND attempts>=?",
                  (encoded({"error":"Interrupted run exceeded recovery limit","output":None,"side_effects":False}),MAX_ATTEMPTS))
        c.execute("UPDATE native_workflow_runs SET status='queued',updated=CURRENT_TIMESTAMP WHERE status='running' AND attempts<?",(MAX_ATTEMPTS,))


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)


def clean_inputs(inputs):
    if not isinstance(inputs,dict) or len(inputs)>engine.MAX_FIELDS:raise ValueError("Provide at most 32 workflow input fields")
    return {engine.ident(k):engine.scalar(v) for k,v in inputs.items()}


def public(row):
    return {k:row[k] for k in ("id","workflow_id","version","status","attempts","created","updated")}


def reserve(c,workflow_id,version,actor,request_id,inputs):
    if type(version) is not int or not 1<=version<2147483647:raise ValueError("Select an explicit published version")
    if not isinstance(request_id,str) or not REQUEST_ID.fullmatch(request_id):raise ValueError("Invalid run request ID")
    data=encoded(clean_inputs(inputs))
    fingerprint=hashlib.sha256(data.encode("ascii")).hexdigest()
    c.execute("BEGIN IMMEDIATE")
    previous=c.execute("SELECT * FROM native_workflow_runs WHERE actor_id=? AND request_id=?",(actor,request_id)).fetchone()
    if previous:
        if (previous["workflow_id"],previous["version"],previous["input_hash"])!=(workflow_id,version,fingerprint):
            raise workflow_store.Conflict("Request ID already used for different run parameters")
        return public(previous),False
    if not workflow_store.snapshot(c,workflow_id,version):return None,False
    if c.execute("SELECT count(*) FROM native_workflow_runs WHERE status IN ('queued','running')").fetchone()[0]>=1000:
        raise ValueError("Native workflow queue is full")
    ident=secrets.token_hex(16)
    c.execute("INSERT INTO native_workflow_runs(id,workflow_id,version,actor_id,request_id,input_hash,inputs) VALUES(?,?,?,?,?,?,?)",
              (ident,workflow_id,version,actor,request_id,fingerprint,data))
    return public(c.execute("SELECT * FROM native_workflow_runs WHERE id=?",(ident,)).fetchone()),True


def claim(c):
    c.execute("BEGIN IMMEDIATE")
    row=c.execute("SELECT * FROM native_workflow_runs WHERE status='queued' AND attempts<? ORDER BY created,id LIMIT 1",(MAX_ATTEMPTS,)).fetchone()
    if not row:return None
    j=dict(row);j["attempts"]+=1
    c.execute("UPDATE native_workflow_runs SET status='running',attempts=?,updated=CURRENT_TIMESTAMP WHERE id=?",(j["attempts"],j["id"]))
    graph=workflow_store.snapshot(c,j["workflow_id"],j["version"])
    j["graph"]=graph["graph"] if graph else None
    return j


def finish(c,j,result):
    c.execute("BEGIN IMMEDIATE")
    current=c.execute("SELECT status,attempts FROM native_workflow_runs WHERE id=?",(j["id"],)).fetchone()
    if not current or current["status"]!="running" or current["attempts"]!=j["attempts"]:return False
    # All receipts and the terminal outcome commit together.
    for i,step in enumerate(result.get("trace",[]),1):
        c.execute("INSERT INTO native_workflow_run_steps(run_id,step,node,kind,outcome,next_node) VALUES(?,?,?,?,?,?)",
                  (j["id"],i,step["node"],step["type"],step["outcome"],step.get("next")))
    summary={k:v for k,v in result.items() if k not in ("trace","status")}
    c.execute("UPDATE native_workflow_runs SET status=?,result=?,updated=CURRENT_TIMESTAMP WHERE id=?",
              (result["status"],encoded(summary),j["id"]))
    return True


def run_one(db):
    with db() as c:j=claim(c)
    if not j:return False
    try:result=engine.simulate(j["graph"],json.loads(j["inputs"]))
    except Exception:result={"status":"failed","output":None,"error":"Native workflow evaluation failed","side_effects":False,"trace":[]}
    with db() as c:finish(c,j,result)
    return True


def worker(db):
    while True:
        try:
            if not run_one(db):time.sleep(.5)
        except Exception:
            # A persistence failure leaves a running claim for bounded startup
            # recovery; never guess that a commit succeeded.
            print("Native workflow worker encountered an internal error",flush=True)
            time.sleep(2)


def list_runs(c,offset=0):
    rows=c.execute("SELECT id,workflow_id,version,status,attempts,created,updated FROM native_workflow_runs ORDER BY created DESC,id DESC LIMIT 51 OFFSET ?",(offset,)).fetchall()
    return {"runs":[public(r) for r in rows[:50]],"has_more":len(rows)>50}


def detail(c,ident):
    row=c.execute("SELECT * FROM native_workflow_runs WHERE id=?",(ident,)).fetchone()
    if not row:return None
    steps=c.execute("SELECT step,node,kind,outcome,next_node FROM native_workflow_run_steps WHERE run_id=? ORDER BY step",(ident,)).fetchall() if row["status"] in ("completed","failed") else []
    return {**public(row),"result":json.loads(row["result"]) if row["result"] else None,
            "trace":[dict(s) for s in steps]}
