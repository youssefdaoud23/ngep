"""Encrypted AI provider catalog. Server-side master key, authenticated ciphertext."""
import hashlib,json,os,re,stat,sqlite3,sys,fcntl
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
import ai_builder

def key_check(key):return hashlib.sha256(b"NGEP-vault-key-v1:"+key).hexdigest()
def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def write_key(path,key):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as handle:handle.write(key);handle.flush();os.fsync(handle.fileno())
    sync_dir(path.parent)
def instance_lock(db_path):
    path=str(db_path)+".instance-lock"
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd);raise RuntimeError("NGEP instance is running; stop it before offline maintenance") from None
    return fd

def create_tables(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS vault_meta(id INTEGER PRIMARY KEY CHECK(id=1), key_check TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS vault_providers(alias TEXT PRIMARY KEY, revision INTEGER NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), nonce BLOB NOT NULL, ciphertext BLOB NOT NULL, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS vault_integrations(alias TEXT PRIMARY KEY, kind TEXT NOT NULL, binding TEXT NOT NULL, revision INTEGER NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), nonce BLOB NOT NULL, ciphertext BLOB NOT NULL);
    """)

class Vault:
    def __init__(self,c,path):
        create_tables(c)
        marker=c.execute("SELECT key_check FROM vault_meta WHERE id=1").fetchone()
        path=Path(path)
        staged=path.with_name(path.name+".next")
        def read_key(p):
            try:fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
            except FileNotFoundError:return None
            with os.fdopen(fd,"rb") as handle:
                info=os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise RuntimeError("Vault key must be a private regular file (0600)")
                key=handle.read(33)
            if len(key)!=32:raise RuntimeError("Invalid vault key file")
            return key
        current=read_key(path)
        pending=read_key(staged)
        if marker:
            if current is not None and key_check(current)==marker[0]:
                key=current
                if pending is not None:staged.unlink();sync_dir(path.parent)
            elif pending is not None and key_check(pending)==marker[0]:
                os.replace(staged,path);sync_dir(path.parent);key=pending
            else:raise RuntimeError("Vault key missing or mismatched; restore original key volume")
        else:
            if pending is not None or c.execute("SELECT 1 FROM vault_providers LIMIT 1").fetchone() or c.execute("SELECT 1 FROM vault_integrations LIMIT 1").fetchone():raise RuntimeError("Vault metadata missing; manual recovery required")
            key=current
            if key is None:
                path.parent.mkdir(parents=True,exist_ok=True)
                key=AESGCM.generate_key(bit_length=256)
                write_key(path,key)
            c.execute("INSERT INTO vault_meta VALUES(1,?)",(key_check(key),))
        self.path=path
        self.cipher=AESGCM(key)
    def aad(self,alias,revision,enabled):
        return ("ngep:provider:v1:"+alias+":"+str(revision)+":"+str(int(enabled))).encode()
    def decrypt(self,row):
        try:
            data=self.cipher.decrypt(row["nonce"],row["ciphertext"],self.aad(row["alias"],row["revision"],row["enabled"]))
            return ai_builder.validate_provider(row["alias"],json.loads(data))
        except (InvalidTag,ValueError,TypeError):raise RuntimeError("Stored provider cannot be decrypted or validated") from None
    def resolve(self,c,env,alias):
        if alias in env:return env[alias]
        row=c.execute("SELECT * FROM vault_providers WHERE alias=? AND enabled=1",(alias,)).fetchone()
        return self.decrypt(row) if row else None
    def catalog(self,c,env,admin=False):
        result=[]
        def add(alias,p,source,enabled,revision):
            entry={"id":alias,"label":p["label"],"model":p["model"],"external":p["kind"]!="ollama","kind":p["kind"]}
            if admin:entry.update(source=source,enabled=bool(enabled),revision=revision,has_token=bool(p["token"]),origin=p["origin"],path=p["path"],token_limit=p["token_limit"],token_parameter=p["token_parameter"],json_mode=p["json_mode"])
            result.append(entry)
        for alias,p in env.items():add(alias,p,"environment",True,0)
        for row in c.execute("SELECT * FROM vault_providers ORDER BY alias"):
            if row["alias"] in env:continue
            if admin or row["enabled"]:add(row["alias"],self.decrypt(row),"vault",row["enabled"],row["revision"])
        return result
    def save(self,c,env,alias,body):
        if not isinstance(alias,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",alias):raise ValueError("Invalid provider alias")
        if alias in env:raise ValueError("Environment providers are read-only; use another alias")
        row=c.execute("SELECT * FROM vault_providers WHERE alias=?",(alias,)).fetchone()
        revision=body.get("revision",0);enabled=body.get("enabled",True)
        if type(revision) is not int or revision!=(row["revision"] if row else 0):raise ValueError("Provider changed; reload")
        if type(enabled) is not bool:raise ValueError("Invalid enabled state")
        if not row and c.execute("SELECT count(*) FROM vault_providers").fetchone()[0]>=50:raise ValueError("Maximum 50 managed providers")
        old=self.decrypt(row) if row else None
        data={**body}
        mode=body.get("credential_action","keep")
        if mode=="keep":
            data["token"]=old["token"] if old else ""
        elif mode=="clear":data["token"]=""
        elif mode=="replace":
            if not isinstance(body.get("token"),str) or not body["token"]:raise ValueError("Enter a new API key")
        else:raise ValueError("Invalid credential action")
        provider=ai_builder.validate_provider(alias,data)
        # Never silently send an existing key to a changed endpoint or API family.
        if old and mode=="keep" and old["token"] and any(provider[k]!=old[k] for k in ("kind","origin","path")):raise ValueError("Replace the API key when changing endpoint or provider type")
        revision+=1;nonce=os.urandom(12)
        ct=self.cipher.encrypt(nonce,json.dumps(provider,separators=(",",":")).encode(),self.aad(alias,revision,enabled))
        c.execute("""INSERT INTO vault_providers(alias,revision,enabled,nonce,ciphertext) VALUES(?,?,?,?,?)
            ON CONFLICT(alias) DO UPDATE SET revision=excluded.revision,enabled=excluded.enabled,nonce=excluded.nonce,ciphertext=excluded.ciphertext,updated=CURRENT_TIMESTAMP""",(alias,revision,int(enabled),nonce,ct))
        return revision
    def remove(self,c,env,alias,revision):
        if alias in env:raise ValueError("Environment providers are read-only")
        if type(revision) is not int or not c.execute("SELECT 1 FROM vault_providers WHERE alias=? AND revision=?",(alias,revision)).fetchone():raise ValueError("Provider changed or missing; reload")
        c.execute("DELETE FROM vault_providers WHERE alias=?",(alias,))

    def integration_aad(self,alias,kind,binding,revision,enabled):
        return json.dumps(["ngep:integration:v1",alias,kind,binding,revision,int(enabled)],separators=(",",":")).encode()
    def integration_decrypt(self,row):
        try:
            return json.loads(self.cipher.decrypt(row["nonce"],row["ciphertext"],self.integration_aad(row["alias"],row["kind"],row["binding"],row["revision"],row["enabled"])))
        except (InvalidTag,ValueError,TypeError):raise RuntimeError("Integration credential cannot be decrypted") from None
    def integration_get(self,c,alias,kind,binding):
        row=c.execute("SELECT * FROM vault_integrations WHERE alias=? AND kind=? AND binding=? AND enabled=1",(alias,kind,binding)).fetchone()
        return self.integration_decrypt(row) if row else None
    def integration_list(self,c):
        return [{k:(bool(r[k]) if k=="enabled" else r[k]) for k in ("alias","kind","binding","revision","enabled")} for r in c.execute("SELECT alias,kind,binding,revision,enabled FROM vault_integrations ORDER BY alias")]
    def integration_save(self,c,alias,kind,binding,body,env_aliases=()):
        if not isinstance(alias,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",alias) or alias in env_aliases:raise ValueError("Invalid or reserved credential alias")
        if kind not in ("rest_bearer","sap_bearer","sap_basic","workflow_bearer"):raise ValueError("Unsupported credential kind")
        row=c.execute("SELECT * FROM vault_integrations WHERE alias=?",(alias,)).fetchone()
        revision=body.get("revision",0);enabled=body.get("enabled",True)
        if type(revision) is not int or revision!=(row["revision"] if row else 0) or type(enabled) is not bool:raise ValueError("Credential changed; reload")
        if row and (row["kind"]!=kind or row["binding"]!=binding):raise ValueError("Credential destination and kind are immutable; create a new alias")
        if not row and c.execute("SELECT count(*) FROM vault_integrations").fetchone()[0]>=100:raise ValueError("Maximum 100 integration credentials")
        mode=body.get("credential_action","replace")
        if mode=="keep" and row:secret=self.integration_decrypt(row)
        elif mode=="replace":
            if kind=="sap_basic":
                user,password=body.get("username"),body.get("password")
                if not isinstance(user,str) or not isinstance(password,str) or not user or not password or ":" in user or any(len(x)>4096 or any(ord(ch)<32 for ch in x) for x in (user,password)):raise ValueError("Enter valid SAP credentials")
                secret={"username":user,"password":password}
            else:
                token=body.get("token")
                if not isinstance(token,str) or not token or len(token)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token):raise ValueError("Enter a valid bearer token")
                secret={"token":token}
        else:raise ValueError("Select a credential action")
        revision+=1;nonce=os.urandom(12)
        ct=self.cipher.encrypt(nonce,json.dumps(secret,separators=(",",":")).encode(),self.integration_aad(alias,kind,binding,revision,enabled))
        c.execute("""INSERT INTO vault_integrations(alias,kind,binding,revision,enabled,nonce,ciphertext) VALUES(?,?,?,?,?,?,?)
          ON CONFLICT(alias) DO UPDATE SET revision=excluded.revision,enabled=excluded.enabled,nonce=excluded.nonce,ciphertext=excluded.ciphertext""",(alias,kind,binding,revision,int(enabled),nonce,ct))
        return revision
    def rest_tokens(self,c,env):
        result=dict(env)
        for row in c.execute("SELECT * FROM vault_integrations WHERE kind='rest_bearer' AND enabled=1"):
            if row["alias"] not in result:result[row["alias"]]={"token":self.integration_decrypt(row)["token"],"origin":row["binding"]}
        return result

    def rotate(self,c):
        """Requires exclusive instance_lock and an offline database connection."""
        new_key=AESGCM.generate_key(bit_length=256)
        next_path=self.path.with_name(self.path.name+".next")
        write_key(next_path,new_key)
        new=AESGCM(new_key)
        try:
            c.execute("BEGIN IMMEDIATE")
            for table in ("vault_providers","vault_integrations"):
                for row in c.execute("SELECT * FROM "+table).fetchall():
                    if table=="vault_providers":aad=self.aad(row["alias"],row["revision"],row["enabled"])
                    else:aad=self.integration_aad(row["alias"],row["kind"],row["binding"],row["revision"],row["enabled"])
                    plaintext=self.cipher.decrypt(row["nonce"],row["ciphertext"],aad)
                    nonce=os.urandom(12)
                    c.execute("UPDATE "+table+" SET nonce=?,ciphertext=? WHERE alias=?",(nonce,new.encrypt(nonce,plaintext,aad),row["alias"]))
            c.execute("UPDATE vault_meta SET key_check=? WHERE id=1",(key_check(new_key),))
            c.commit()
        except Exception:
            c.rollback()
            # Leave the staged key: startup checks the committed DB fingerprint.
            raise
        os.replace(next_path,self.path);sync_dir(self.path.parent)
        self.cipher=new

if __name__=="__main__":
    if sys.argv[1:]!=["rotate","--confirm"]:raise SystemExit("Usage: python vault.py rotate --confirm (stop NGEP and back up both volumes first)")
    import database
    db=os.getenv("NGEP_DB","studio.db");dsn,schema=database.pg_settings()
    if not dsn and not Path(db).is_file():raise SystemExit("Database missing; refusing to create it")
    with database.maintenance_guard(db,dsn,schema):
        if not dsn:database.require_sqlite(db)
        c=database.connect(db,dsn,schema)
        try:
            database.prepare_backend(c,db)
            v=Vault(c,os.getenv("NGEP_VAULT_KEY_FILE",db+".vault-key"));c.commit()
            v.rotate(c)
            print("Vault master key rotated. Back up the matching database and key again.")
        finally:c.close()
