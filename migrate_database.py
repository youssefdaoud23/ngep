"""Explicit offline SQLite -> PostgreSQL migration; never overwrite a destination."""
import argparse,base64,hashlib,json,os,re,sqlite3,sys
from pathlib import Path
import database,vault
# Dependency order. New persistent tables must be added to this manifest before release.
TABLES=("apps","versions","submissions","data_tables","data_records","api_operations","submission_records",
        "automation_jobs","automation_attempts","users","app_grants","audit_events","app_favorites","oidc_links",
        "agent_keys","agent_grants","agent_proposals","vault_meta","vault_providers","vault_integrations")
IDENT=re.compile(r"[a-z][a-z0-9_]{0,63}")
def quoted(name):
    if not IDENT.fullmatch(name):raise ValueError("Unexpected database identifier")
    return '"'+name+'"'
def encode(value):
    if isinstance(value,bytes):return {"bytes_b64":base64.b64encode(value).decode("ascii")}
    return value
def checksum(rows):
    digest=hashlib.sha256();count=0
    for row in rows:
        payload=json.dumps([encode(x) for x in row],ensure_ascii=True,allow_nan=False,separators=(",",":")).encode()
        digest.update(payload+b"\n");count+=1
    return count,digest.hexdigest()
def copy_table(src,dst,table):
    meta=src.execute("PRAGMA table_info("+quoted(table)+")").fetchall()
    if not meta:raise ValueError("Missing source table "+table)
    cols=[r["name"] for r in meta]
    pk=[r["name"] for r in sorted(meta,key=lambda r:r["pk"]) if r["pk"]]
    if not pk:raise ValueError("Source table lacks primary key: "+table)
    if table=="submissions":cols.append("submission_order")
    expected={r[0] for r in dst.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=? AND table_name=?",(dst.schema,table))}
    if set(cols)!=expected:raise ValueError("Source/destination columns differ for "+table)
    colsql=",".join(quoted(c) for c in cols)
    source_cols=",".join("rowid AS "+quoted(c) if c=="submission_order" else quoted(c) for c in cols)
    order=",".join(quoted(c) for c in pk)
    source_sql="SELECT "+source_cols+" FROM "+quoted(table)+" ORDER BY "+order
    dest_sql="SELECT "+colsql+" FROM "+quoted(table)+" ORDER BY "+order
    insert="INSERT INTO "+quoted(table)+" ("+colsql+") VALUES ("+",".join("?" for _ in cols)+")"
    cur=src.execute(source_sql)
    while batch:=cur.fetchmany(200):
        dst.executemany(insert,[tuple(r) for r in batch])
    src_sum=checksum(tuple(r) for r in src.execute(source_sql))
    dst_sum=checksum(tuple(r[c] for c in cols) for r in dst.execute(dest_sql))
    if src_sum!=dst_sum:raise ValueError("Verification failed for "+table)
    if table in ("audit_events","submissions"):
        col="id" if table=="audit_events" else "submission_order"
        maximum=dst.execute("SELECT MAX("+quoted(col)+") FROM "+quoted(table)).fetchone()[0]
        # Keep the source's autoincrement high-water mark for audit_events.
        if table=="audit_events":
            seq=src.execute("SELECT seq FROM sqlite_sequence WHERE name='audit_events'").fetchone()
            maximum=max(maximum or 0,seq[0] if seq else 0)
        dst.execute("SELECT setval(pg_get_serial_sequence(?,?),?,?)",(dst.schema+"."+table,col,maximum or 1,bool(maximum)))
    return {"table":table,"rows":src_sum[0],"sha256":src_sum[1]}
def migrate(source,dst,key_path,init=False):
    import studio
    if not init and not Path(source).is_file():raise ValueError("Source SQLite database not found")
    if init and Path(source).exists():raise ValueError("SQLite database exists; use migrate, not init")
    if Path(str(key_path)+".next").exists():raise ValueError("Resolve pending vault key rotation on the source before migration")
    dst.create_schema()
    studio.initialize_schema(dst,recover=False)
    reports=[]
    if not init:
        src=sqlite3.connect(Path(source).resolve().as_uri()+"?mode=ro",uri=True)
        src.row_factory=sqlite3.Row
        try:
            src.execute("PRAGMA query_only=ON");src.execute("BEGIN")
            if src.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or src.execute("PRAGMA foreign_key_check").fetchone():raise ValueError("Source SQLite integrity or foreign key check failed")
            actual={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if actual!=set(TABLES):raise ValueError("Source schema is not current; update NGEP on SQLite first")
            marker=src.execute("SELECT key_check FROM vault_meta WHERE id=1").fetchone()
            if not marker or not Path(key_path).is_file() or vault.key_check(Path(key_path).read_bytes())!=marker[0]:raise ValueError("Source vault key missing or mismatched")
            for table in TABLES:reports.append(copy_table(src,dst,table))
        finally:src.close()
    v=vault.Vault(dst,key_path)
    # Check authenticated ciphertext, not merely row counts.
    for row in dst.execute("SELECT * FROM vault_providers"):v.decrypt(row)
    for row in dst.execute("SELECT * FROM vault_integrations"):v.integration_decrypt(row)
    dst.execute("CREATE TABLE ngep_backend_meta(id INTEGER PRIMARY KEY CHECK(id=1),format_version INTEGER NOT NULL,source TEXT NOT NULL)")
    dst.execute("INSERT INTO ngep_backend_meta VALUES(1,1,?)",("fresh" if init else "sqlite",))
    dst.commit()
    return reports

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["init","migrate"])
    parser.add_argument("--confirm",action="store_true")
    a=parser.parse_args()
    if not a.confirm:parser.error("Stop NGEP, back up both volumes and confirm the empty destination")
    source=os.getenv("NGEP_DB","studio.db");key=os.getenv("NGEP_VAULT_KEY_FILE",source+".vault-key")
    dsn,schema=database.pg_settings()
    if not dsn:parser.error("Set NGEP_DATABASE_URL to an approved PostgreSQL database")
    try:
        with database.maintenance_guard(source,dsn,schema):
            c=database.Postgres(dsn,schema)
            try:
                report=migrate(source,c,key,init=a.action=="init")
                print(json.dumps({"status":"verified","source_unchanged":True,"tables":report},indent=2))
            except Exception:
                c.rollback();raise
            finally:c.close()
    except ValueError as exc:raise SystemExit(str(exc))
    except Exception:raise SystemExit("Database operation failed; destination transaction rolled back. Preserve the source and vault; check PostgreSQL connectivity/permissions.") from None
if __name__=="__main__":main()
