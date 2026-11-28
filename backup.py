"""Offline SQLite snapshot, verification and safe restore staging. Never overwrite."""
import argparse,hashlib,json,os,re,sqlite3,stat,sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import database,vault
FORMAT="ngep-sqlite-backup-v1"
FILES=("studio.db","master.key")
def private_file(path,limit=None):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise ValueError("Backup/key files must be private regular files")
        result=handle.read(limit+1 if limit is not None else -1)
    if limit is not None and len(result)>limit:raise ValueError("Invalid file size")
    return result
def hash_file(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise ValueError("Backup files must be private regular files")
        h=hashlib.sha256()
        for chunk in iter(lambda:handle.read(1024*1024),b""):h.update(chunk)
        return {"sha256":h.hexdigest(),"bytes":info.st_size}
def private_directory(path,create=False):
    if create:path.mkdir(mode=0o700)
    info=path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode&0o077:raise ValueError("Backup directory must be private (0700)")
def inspect_snapshot(db_path,key_path):
    key=private_file(key_path,32)
    if len(key)!=32:raise ValueError("Invalid backup key")
    c=sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro",uri=True);c.row_factory=sqlite3.Row
    try:
        c.execute("PRAGMA query_only=ON")
        if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or c.execute("PRAGMA foreign_key_check").fetchone():raise ValueError("SQLite integrity or foreign key check failed")
        marker=c.execute("SELECT key_check FROM vault_meta WHERE id=1").fetchone()
        if not marker or marker[0]!=vault.key_check(key):raise ValueError("Backup database and vault key do not match")
        # Verify without initializing or changing the restored vault.
        v=object.__new__(vault.Vault);v.cipher=AESGCM(key)
        for row in c.execute("SELECT * FROM vault_providers"):v.decrypt(row)
        for row in c.execute("SELECT * FROM vault_integrations"):v.integration_decrypt(row)
        tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts={}
        for name in tables:
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}",name):raise ValueError("Unknown database identifier")
            counts[name]=c.execute('SELECT count(*) FROM "'+name+'"').fetchone()[0]
        return counts
    finally:c.close()
def copy_private(src,dst):
    sfd=os.open(src,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        info=os.fstat(sfd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise ValueError("Source backup file is not private")
        fd=os.open(dst,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as out,os.fdopen(sfd,"rb",closefd=False) as inp:
            import shutil
            shutil.copyfileobj(inp,out,1024*1024);out.flush();os.fsync(out.fileno())
    finally:os.close(sfd)
def create(source,key_path,dest):
    source=Path(source);key_path=Path(key_path);dest=Path(dest)
    if not source.is_file() or not stat.S_ISREG(source.lstat().st_mode):raise ValueError("SQLite source must be an existing regular file")
    if Path(str(key_path)+".next").exists():raise ValueError("Resolve pending vault rotation first")
    with database.maintenance_guard(source,"","ngep"):
        database.require_sqlite(source)
        key=private_file(key_path,32)
        if len(key)!=32:raise ValueError("Invalid vault key")
        private_directory(dest,create=True)
        target=dest/"studio.db";fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        src=sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True);out=sqlite3.connect(target)
        try:src.backup(out);out.execute("PRAGMA journal_mode=DELETE");out.commit()
        finally:out.close();src.close()
        with target.open("rb") as h:os.fsync(h.fileno())
        vault.write_key(dest/"master.key",key)
        counts=inspect_snapshot(target,dest/"master.key")
        manifest={"format":FORMAT,"files":{name:hash_file(dest/name) for name in FILES},"tables":counts}
        vault.write_key(dest/"manifest.json",json.dumps(manifest,sort_keys=True,indent=2).encode())
        vault.sync_dir(dest)
        return verify(dest)
def verify(directory):
    directory=Path(directory);private_directory(directory)
    manifest=json.loads(private_file(directory/"manifest.json",65536))
    if not isinstance(manifest,dict) or manifest.get("format")!=FORMAT or set(manifest.get("files",{}))!=set(FILES):raise ValueError("Invalid backup manifest")
    if any(hash_file(directory/name)!=manifest["files"][name] for name in FILES):raise ValueError("Backup checksum or file size mismatch")
    counts=inspect_snapshot(directory/"studio.db",directory/"master.key")
    if counts!=manifest.get("tables"):raise ValueError("Backup row counts differ")
    return {"status":"verified","tables":counts,"files":len(FILES)}
def stage_restore(directory,destination):
    directory=Path(directory);destination=Path(destination);verify(directory)
    private_directory(destination,create=True)
    for name in (*FILES,"manifest.json"):copy_private(directory/name,destination/name)
    vault.sync_dir(destination)
    return verify(destination)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["create","verify","stage-restore"])
    parser.add_argument("--backup",required=True)
    parser.add_argument("--destination")
    parser.add_argument("--confirm",action="store_true")
    a=parser.parse_args()
    try:
        if a.action=="create":
            if not a.confirm:parser.error("Stop NGEP and confirm offline backup")
            if database.pg_settings()[0]:raise ValueError("SQLite backup utility does not support PostgreSQL; see OPERATIONS.md")
            source=os.getenv("NGEP_DB","studio.db")
            result=create(source,os.getenv("NGEP_VAULT_KEY_FILE",source+".vault-key"),a.backup)
        elif a.action=="stage-restore":
            if not a.confirm or not a.destination:parser.error("Confirm restore into a new, empty staging directory")
            result=stage_restore(a.backup,a.destination)
        else:result=verify(a.backup)
        print(json.dumps(result,sort_keys=True,indent=2))
    except Exception:
        raise SystemExit("Backup/verification failed. No existing destination is overwritten. Preserve source and inspect private file permissions, manifest, database integrity and vault pairing.") from None
if __name__=="__main__":main()
