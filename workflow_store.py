"""Versioned native workflow definitions; persistence never dispatches a run."""
import json
import secrets
import native_workflow as engine


class Conflict(ValueError):
    pass


def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS native_workflows(
      id TEXT PRIMARY KEY, name TEXT NOT NULL, draft TEXT NOT NULL,
      draft_revision INTEGER NOT NULL DEFAULT 1, published INTEGER NOT NULL DEFAULT 0,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS native_workflow_versions(
      workflow_id TEXT NOT NULL REFERENCES native_workflows(id),
      version INTEGER NOT NULL, graph TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(workflow_id,version)
    );
    """)


def canonical(graph):
    return json.dumps(engine.validate(graph), sort_keys=True, separators=(",",":"), ensure_ascii=True, allow_nan=False)


def public(row):
    return {k:row[k] for k in ("id","name","draft_revision","published","created","updated")}


def list_workflows(c,offset=0):
    rows=c.execute("SELECT id,name,draft_revision,published,created,updated FROM native_workflows ORDER BY id LIMIT 51 OFFSET ?",(offset,)).fetchall()
    return {"workflows":[public(r) for r in rows[:50]],"has_more":len(rows)>50}


def get(c,ident):
    row=c.execute("SELECT * FROM native_workflows WHERE id=?",(ident,)).fetchone()
    return {**public(row),"graph":json.loads(row["draft"])} if row else None


def create(c,graph):
    encoded=canonical(graph)
    ident=secrets.token_hex(12)
    c.execute("INSERT INTO native_workflows(id,name,draft) VALUES(?,?,?)",(ident,json.loads(encoded)["name"],encoded))
    return get(c,ident)


def expected(revision):
    if type(revision) is not int or not 1<=revision<2147483647:
        raise ValueError("Valid expected_revision required")


def check(row,revision):
    if row["draft_revision"]!=revision:
        raise Conflict("Workflow draft changed; reload before saving or publishing")


def save(c,ident,graph,revision):
    expected(revision)
    encoded=canonical(graph)
    c.execute("BEGIN IMMEDIATE")
    row=get(c,ident)
    if not row:return None
    check(row,revision)
    c.execute("UPDATE native_workflows SET name=?,draft=?,draft_revision=draft_revision+1,updated=CURRENT_TIMESTAMP WHERE id=?",
              (json.loads(encoded)["name"],encoded,ident))
    return get(c,ident)


def publish(c,ident,revision):
    expected(revision)
    c.execute("BEGIN IMMEDIATE")
    row=get(c,ident)
    if not row:return None
    check(row,revision)
    version=row["published"]+1
    if version>=2147483647:raise ValueError("Workflow version limit reached")
    c.execute("INSERT INTO native_workflow_versions(workflow_id,version,graph) VALUES(?,?,?)",
              (ident,version,canonical(row["graph"])))
    # Advance revision on publish too: a duplicate click or stale tab cannot
    # publish another version without a new explicit review.
    c.execute("UPDATE native_workflows SET published=?,draft_revision=draft_revision+1,updated=CURRENT_TIMESTAMP WHERE id=?",(version,ident))
    return get(c,ident)


def history(c,ident,offset=0):
    if not get(c,ident):return None
    rows=c.execute("SELECT version,created FROM native_workflow_versions WHERE workflow_id=? ORDER BY version DESC LIMIT 51 OFFSET ?",(ident,offset)).fetchall()
    return {"versions":[dict(r) for r in rows[:50]],"has_more":len(rows)>50}


def snapshot(c,ident,version):
    if type(version) is not int or not 1<=version<2147483647:raise ValueError("Invalid workflow version")
    row=c.execute("SELECT graph,created FROM native_workflow_versions WHERE workflow_id=? AND version=?",(ident,version)).fetchone()
    return {"id":ident,"version":version,"graph":json.loads(row["graph"]),"created":row["created"]} if row else None


def simulate(c,ident,version,inputs):
    row=get(c,ident) if version=="draft" else snapshot(c,ident,version)
    if not row:return None
    result=engine.simulate(row["graph"],inputs)
    return {**result,"workflow_id":ident,"version":version,**({"draft_revision":row["draft_revision"]} if version=="draft" else {})}
