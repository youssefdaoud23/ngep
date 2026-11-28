import os,tempfile,unittest
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import backup,database,studio,vault,workflow_store,workflow_runs,reusable_blocks
import native_workflow
from test_native_workflow import fixture
from test_reusable_blocks import fixture as block_fixture
class BackupTest(unittest.TestCase):
    def test_verified_backup_and_non_destructive_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/"source.db";key=root/"key";dest=root/"snapshot";restored=root/"restored"
            c=database.connect(source)
            try:
                studio.initialize_schema(c,recover=False)
                v=vault.Vault(c,key)
                v.save(c,{},"fixture",{"kind":"compatible","origin":"https://example.com","model":"fixture","token":"backup-secret","credential_action":"replace"})
                c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",("a","Fixture",'{"name":"Fixture"}'))
                c.commit()
                workflow=workflow_store.create(c,fixture());c.commit()
                published=workflow_store.publish(c,workflow["id"],1);c.commit()
                run,_=workflow_runs.reserve(c,workflow["id"],1,"root","d"*32,{"amount":1200});c.commit()
                claimed=workflow_runs.claim(c);c.commit()
                workflow_runs.finish(c,claimed,native_workflow.simulate(claimed["graph"],{"amount":1200}));c.commit()
                receipt=workflow_runs.detail(c,run["id"])
                c.commit()
                block=reusable_blocks.create(c,"root","Contact fixture",block_fixture(),"group",studio.validate_schema);c.commit()
                definition=c.execute("SELECT definition FROM reusable_block_versions WHERE block_id=?",(block["id"],)).fetchone()[0]



                c.commit()
            finally:c.close()
            before=source.read_bytes();original_key=key.read_bytes()
            lock=vault.instance_lock(source)
            try:
                with self.assertRaises(RuntimeError):backup.create(source,key,dest)
            finally:os.close(lock)
            self.assertFalse(dest.exists())
            self.assertEqual(backup.create(source,key,dest)["tables"]["apps"],1)
            self.assertEqual(backup.stage_restore(dest,restored)["status"],"verified")
            with self.assertRaises(FileExistsError):backup.stage_restore(dest,restored)
            self.assertEqual((restored/"master.key").read_bytes(),original_key)
            restored_db=database.connect(restored/"studio.db")
            try:
                self.assertEqual(workflow_store.get(restored_db,workflow["id"]),published)
                self.assertEqual(workflow_runs.detail(restored_db,run["id"]),receipt)
                self.assertEqual(reusable_blocks.list_blocks(restored_db,"root"),[block])
                self.assertEqual(restored_db.execute("SELECT definition FROM reusable_block_versions WHERE block_id=?",(block["id"],)).fetchone()[0],definition)
                self.assertEqual(workflow_store.snapshot(restored_db,workflow["id"],1)["graph"],published["graph"])
            finally:restored_db.close()

            self.assertEqual(source.read_bytes(),before);self.assertEqual(key.read_bytes(),original_key)
            with (dest/"studio.db").open("ab") as h:h.write(b"tampered")
            with self.assertRaises(ValueError):backup.verify(dest)
            self.assertEqual(backup.verify(restored)["status"],"verified")
