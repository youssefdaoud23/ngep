"""Owner-scoped immutable portable component snapshots.

Version one supports local input/display/layout trees only. Contextual
dependencies are rejected, not stripped. Instantiation is a pure copy,
never a write to an app or a live link to a block.
"""
import json
import secrets

import workflow_store

MAX_BLOCKS=100
MAX_VERSIONS=50
MAX_BYTES=65536
PORTABLE={"text","textarea","number","checkbox","email","date","select","radio","switch","time","url",
          "heading","paragraph","divider","callout","badge","metric","spacer","section","columns"}


def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS reusable_blocks(
      id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, name TEXT NOT NULL,
      latest INTEGER NOT NULL DEFAULT 1, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS blocks_owner_idx ON reusable_blocks(owner_id,id);
    CREATE TABLE IF NOT EXISTS reusable_block_versions(
      block_id TEXT NOT NULL REFERENCES reusable_blocks(id), version INTEGER NOT NULL,
      definition TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(block_id,version)
    );
    """)


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n.get("children",[]))


def depth(n):
    return 1+max((depth(ch) for ch in n.get("children",[])),default=0)


def extract(schema,component_id,validate_schema):
    clean=validate_schema(schema)
    if "pages" not in clean or not isinstance(component_id,str):raise ValueError("Select a version 2 component")
    all_nodes=list(walk([n for p in clean["pages"] for n in p["children"]]))
    root=next((n for n in all_nodes if n["id"]==component_id),None)
    if root is None:raise ValueError("Selected component not found")
    nodes=list(walk([root]));ids={n["id"] for n in nodes}
    if any(n["type"] not in PORTABLE for n in nodes):
        raise ValueError("Reusable blocks currently support local inputs, display and layout only; action, API, SAP and live data components require explicit dependency mapping")
    if ids.intersection(clean.get("data_binding",{}).get("mapping",{})):
        raise ValueError("Selected block has table field mappings; portable blocks cannot drop them")
    if any(r["when"]["field"] in ids or r.get("target") in ids for r in clean.get("rules",[])):
        raise ValueError("Selected block participates in business rules; portable blocks cannot drop them")
    if any(ids.intersection(n.get("parameter_bindings",{}).values()) for n in all_nodes):
        raise ValueError("Selected block supplies API parameters; portable blocks cannot drop them")
    # Do not accept arbitrary ignored properties on the selected source tree.
    raw=next(n for p in schema["pages"] for n in walk(p["children"]) if n["id"]==component_id)
    for before,after in zip(walk([raw]),nodes):
        if set(before)-set(after):raise ValueError("Selected component has unsupported properties")
    result=json.dumps(root,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
    if len(result)>MAX_BYTES:raise ValueError("Reusable block exceeds 64 KiB")
    return result


def get(c,owner,ident):
    row=c.execute("SELECT id,name,latest,created FROM reusable_blocks WHERE owner_id=? AND id=?",(owner,ident)).fetchone()
    return dict(row) if row else None


def list_blocks(c,owner):
    return [dict(r) for r in c.execute("SELECT id,name,latest,created FROM reusable_blocks WHERE owner_id=? ORDER BY name,id LIMIT 100",(owner,))]


def history(c,owner,ident):
    if not get(c,owner,ident):return None
    return [dict(r) for r in c.execute("SELECT version,created FROM reusable_block_versions WHERE block_id=? ORDER BY version DESC",(ident,))]


def create(c,owner,name,schema,component_id,validate_schema):
    if not isinstance(name,str) or not name.strip() or len(name.strip())>100:raise ValueError("Block name must be 1–100 characters")
    definition=extract(schema,component_id,validate_schema)
    c.execute("BEGIN IMMEDIATE")
    if c.execute("SELECT count(*) FROM reusable_blocks WHERE owner_id=?",(owner,)).fetchone()[0]>=MAX_BLOCKS:raise ValueError("Maximum 100 reusable blocks per owner")
    ident=secrets.token_hex(12)
    c.execute("INSERT INTO reusable_blocks(id,owner_id,name) VALUES(?,?,?)",(ident,owner,name.strip()))
    c.execute("INSERT INTO reusable_block_versions(block_id,version,definition) VALUES(?,?,?)",(ident,1,definition))
    return get(c,owner,ident)


def new_version(c,owner,ident,expected,schema,component_id,validate_schema):
    if type(expected) is not int or not 1<=expected<=MAX_VERSIONS:raise ValueError("Invalid expected block version")
    definition=extract(schema,component_id,validate_schema)
    c.execute("BEGIN IMMEDIATE")
    item=get(c,owner,ident)
    if item is None:return None
    if item["latest"]!=expected:raise workflow_store.Conflict("Block version changed; reopen the library")
    if expected>=MAX_VERSIONS:raise ValueError("Maximum 50 versions per block")
    c.execute("INSERT INTO reusable_block_versions(block_id,version,definition) VALUES(?,?,?)",(ident,expected+1,definition))
    c.execute("UPDATE reusable_blocks SET latest=? WHERE id=?",(expected+1,ident))
    return get(c,owner,ident)


def instantiate(c,owner,ident,version,validate_schema):
    if type(version) is not int or not 1<=version<=MAX_VERSIONS:raise ValueError("Select an exact block version")
    if not get(c,owner,ident):return None
    row=c.execute("SELECT definition FROM reusable_block_versions WHERE block_id=? AND version=?",(ident,version)).fetchone()
    if row is None:return None
    root=json.loads(row["definition"])
    # Revalidate persisted data as a standalone subtree before copying.
    shell={"name":"Portable block","schema_version":2,"workflow":False,"pages":[{"id":"block-"+secrets.token_hex(12),"label":"Block","children":[root]}]}
    root=json.loads(extract(shell,root["id"],validate_schema))
    for n in walk([root]):n["id"]=secrets.token_hex(12)
    return {"block_id":ident,"version":version,"node":root,"count":sum(1 for _ in walk([root])),"depth":depth(root)}
