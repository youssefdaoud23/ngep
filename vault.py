"""Encrypted AI provider catalog. Server-side master key, authenticated ciphertext."""
import hashlib,json,os,re,stat
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
import ai_builder

class Vault:
    def __init__(self,c,path):
        c.executescript("""
        CREATE TABLE IF NOT EXISTS vault_meta(id INTEGER PRIMARY KEY CHECK(id=1), key_check TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS vault_providers(alias TEXT PRIMARY KEY, revision INTEGER NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), nonce BLOB NOT NULL, ciphertext BLOB NOT NULL, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
        marker=c.execute("SELECT key_check FROM vault_meta WHERE id=1").fetchone()
        path=Path(path)
        try:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        except FileNotFoundError:
            if marker or c.execute("SELECT 1 FROM vault_providers LIMIT 1").fetchone():raise RuntimeError("Vault key missing; restore the original key volume")
            path.parent.mkdir(parents=True,exist_ok=True)
            key=AESGCM.generate_key(bit_length=256)
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as handle:handle.write(key);handle.flush();os.fsync(handle.fileno())
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as handle:
            info=os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077:raise RuntimeError("Vault key must be a private regular file (0600)")
            key=handle.read(33)
        if len(key)!=32:raise RuntimeError("Invalid vault key file")
        check=hashlib.sha256(b"NGEP-vault-key-v1:"+key).hexdigest()
        if marker and marker[0]!=check:raise RuntimeError("Vault key mismatch; restore original key")
        if not marker:c.execute("INSERT INTO vault_meta VALUES(1,?)",(check,))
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
