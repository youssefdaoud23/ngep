import os,sqlite3,tempfile,unittest,json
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

    def test_offline_master_key_rotation_and_recovery(self):
        from vault import instance_lock,key_check,write_key
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"db";key=Path(tmp)/"key"
            lock=instance_lock(db)
            try:
                with self.assertRaises(RuntimeError):instance_lock(db)
                c=sqlite3.connect(db);c.row_factory=sqlite3.Row
                v=Vault(c,key);v.save(c,{},"test",{"kind":"anthropic","model":"fixture","token":"private-key","credential_action":"replace"})
                v.integration_save(c,"rest","rest_bearer","https://example.com",{"token":"second-secret"});c.commit()
                old=key.read_bytes()
                v.rotate(c)
                self.assertNotEqual(key.read_bytes(),old)
                self.assertEqual(Vault(c,key).resolve(c,{},"test")["token"],"private-key")
                self.assertEqual(Vault(c,key).integration_get(c,"rest","rest_bearer","https://example.com")["token"],"second-secret")
                # Simulate a crash after SQLite commit and before key promotion.
                with patch("vault.os.replace",side_effect=OSError("simulated crash")):
                    with self.assertRaises(OSError):v.rotate(c)
                self.assertTrue(key.with_name("key.next").exists())
                recovered=Vault(c,key)
                self.assertFalse(key.with_name("key.next").exists())
                self.assertEqual(recovered.resolve(c,{},"test")["token"],"private-key")
                # An uncommitted staged key is discarded when the old key matches.
                write_key(key.with_name("key.next"),AESGCM.generate_key(bit_length=256))
                Vault(c,key)
                self.assertFalse(key.with_name("key.next").exists())
                c.close()
            finally:os.close(lock)
    def test_integration_binding(self):
        import api_designer
        with tempfile.TemporaryDirectory() as tmp:
            c=sqlite3.connect(Path(tmp)/"data.db");c.row_factory=sqlite3.Row
            v=Vault(c,Path(tmp)/"key")
            origin="https://example.com"
            v.integration_save(c,"rest","rest_bearer",origin,{"token":"secret-rest-key"})
            tokens=v.rest_tokens(c,{})
            op={"name":"Read","origin":origin,"method":"GET","path":"/items","token_alias":"rest"}
            self.assertEqual(api_designer.validate_operation(op,[origin,"https://other.example"],tokens)["origin"],origin)
            with self.assertRaises(ValueError):api_designer.validate_operation({**op,"origin":"https://other.example"},[origin,"https://other.example"],tokens)
            with self.assertRaises(ValueError):v.integration_save(c,"rest","rest_bearer","https://other.example",{"revision":1,"credential_action":"keep"})
            self.assertNotIn("secret-rest-key",json.dumps(v.integration_list(c)))
            v.integration_save(c,"rest","rest_bearer",origin,{"revision":1,"enabled":False,"credential_action":"keep"})
            self.assertNotIn("rest",v.rest_tokens(c,{}))
            v.integration_save(c,"sap","sap_basic","service:hash",{"username":"user","password":"secret"})
            self.assertEqual(v.integration_get(c,"sap","sap_basic","service:hash")["password"],"secret")
            self.assertIsNone(v.integration_get(c,"sap","sap_basic","service:changed"))
            c.close()
