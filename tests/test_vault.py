import os,sqlite3,tempfile,unittest
from pathlib import Path
from vault import Vault
class VaultTests(unittest.TestCase):
    def test_encryption_rotation_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"data.db";key=Path(tmp)/"key"
            c=sqlite3.connect(db);c.row_factory=sqlite3.Row
            v=Vault(c,key)
            body={"kind":"anthropic","model":"test","token":"private-api-secret","credential_action":"replace"}
            v.save(c,{},"claude",body);c.commit()
            self.assertNotIn(b"private-api-secret",db.read_bytes())
            self.assertEqual(v.resolve(c,{},"claude")["token"],body["token"])
            self.assertEqual(key.stat().st_mode&0o777,0o600)
            new=Vault(c,key)
            new.save(c,{},"claude",{**body,"revision":1,"token":"rotated-secret"});c.commit()
            self.assertEqual(new.resolve(c,{},"claude")["token"],"rotated-secret")
            self.assertNotIn(b"rotated-secret",db.read_bytes())
            original=key.read_bytes();key.unlink()
            with self.assertRaises(RuntimeError):Vault(c,key)
            key.write_bytes(os.urandom(32));key.chmod(0o600)
            with self.assertRaises(RuntimeError):Vault(c,key)
            key.write_bytes(original)
            self.assertEqual(Vault(c,key).resolve(c,{},"claude")["token"],"rotated-secret")
            c.execute("UPDATE vault_providers SET revision=3 WHERE alias='claude'")
            with self.assertRaises(RuntimeError):v.resolve(c,{},"claude")
            c.close()
