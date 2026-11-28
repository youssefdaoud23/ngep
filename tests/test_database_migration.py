import hashlib,json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import database,vault,migrate_database,studio,workflow_store,workflow_runs,reusable_blocks
import native_workflow
from test_native_workflow import fixture
from test_reusable_blocks import fixture as block_fixture

@unittest.skipUnless(os.getenv("NGEP_TEST_DATABASE_URL"),"PostgreSQL integration fixture required")
class MigrationTest(unittest.TestCase):
    def test_preserves_every_table_and_refuses_overwrite(self):
        dsn=os.environ["NGEP_TEST_DATABASE_URL"];schema="ngep_migration_"+os.urandom(6).hex()
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"studio.db";key=Path(tmp)/"key"
            c=database.connect(src)
            try:
                studio.initialize_schema(c,recover=False);v=vault.Vault(c,key)
                app={"name":"Migration fixture","schema_version":2,"pages":[{"id":"p","label":"Page","children":[]}],"workflow":False}
                c.execute("INSERT INTO apps(id,name,draft,published,draft_revision) VALUES(?,?,?,?,?)",("a","Migration fixture",json.dumps(app),1,7))
                c.execute("INSERT INTO versions VALUES(?,?,?)",("a",1,json.dumps(app)))
                c.execute("INSERT INTO submissions(id,app_id,version,values_json,delivery) VALUES(?,?,?,?,?)",("s","a",1,"{}","disabled"))
                c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",("t","Inventory",'[{"key":"x","label":"X","type":"number","required":false},{"key":"relation","label":"Related","type":"relation","required":false,"target_table":"aaaaaaaaaaaaaaaaaaaaaaaa","target_label":"name"}]'))
                c.execute("INSERT INTO data_records(id,table_id,values_json) VALUES(?,?,?)",("r","t",'{"x":12,"relation":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}'))
                c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",("aaaaaaaaaaaaaaaaaaaaaaaa","Target",'[{"key":"name","label":"Name","type":"text","required":false}]'))
                c.execute("INSERT INTO data_records(id,table_id,values_json) VALUES(?,?,?)",("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","aaaaaaaaaaaaaaaaaaaaaaaa",'{"name":"Target"}'))
                c.execute("INSERT INTO record_links VALUES(?,?,?)",("r","relation","bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"))
                c.execute("INSERT INTO api_operations(id,name,definition) VALUES(?,?,?)",("o","Sample",json.dumps({"method":"GET","name":"Sample","origin":"https://example.com","path":"/","token_alias":""})))
                c.execute("INSERT INTO submission_records VALUES(?,?)",("s","r"))
                c.execute("INSERT INTO offline_instance VALUES(1,?)",("fixture-instance",))
                c.execute("INSERT INTO submission_receipts(id,actor,app_id,request_hash,submission_id,result_json) VALUES(?,?,?,?,?,?)",("receipt-offline","root","a","fixture","s",'{"id":"s"}'))
                c.execute("INSERT INTO automation_jobs(id,submission_id,target,destination_hash,status,next_at) VALUES(?,?,?,?,?,?)",("j","s","default","hash","delivered",123.456789))
                c.execute("INSERT INTO automation_attempts(job_id,number,outcome) VALUES(?,?,?)",("j",1,"delivered"))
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



                c.execute("INSERT INTO sap_write_receipts(id,actor,service,entity,operation,request_hash,status) VALUES(?,?,?,?,?,?,?)",("receipt","root","ngep-demo","Materials","create","fixture","succeeded"))
                c.execute("INSERT INTO users(id,username,password_hash,role) VALUES(?,?,?,?)",("u","member","fixture","user"))
                c.execute("INSERT INTO app_grants VALUES(?,?)",("u","a"))
                c.execute("INSERT INTO audit_events(actor,role,action,status,peer) VALUES(?,?,?,?,?)",("member","user","GET /api/apps",200,"127.0.0.1"))
                c.execute("INSERT INTO app_favorites VALUES(?,?)",("u","a"))
                c.execute("INSERT INTO oidc_links VALUES(?,?,?,?)",("https://id.example","client","subject","u"))
                c.execute("INSERT INTO agent_keys(id,label,digest,mode,expires) VALUES(?,?,?,?,?)",("k","Agent","fixture","read",2000000000))
                c.execute("INSERT INTO agent_grants VALUES(?,?)",("k","a"))
                c.execute("INSERT INTO agent_proposals(id,key_id,app_id,revision,schema,summary) VALUES(?,?,?,?,?,?)",("p","k","a",7,json.dumps(app),"Fixture"))
                v.save(c,{},"local",{"kind":"compatible","origin":"https://example.com","model":"fixture","token":"fixture-secret","credential_action":"replace"})
                v.integration_save(c,"rest","rest_bearer","https://example.com",{"token":"fixture-secret-2"})
                c.commit()
            finally:c.close()
            before=hashlib.sha256(src.read_bytes()).digest();key_before=key.read_bytes()
            pg=database.Postgres(dsn,schema)
            try:
                with database.maintenance_guard(src,dsn,schema):
                    report=migrate_database.migrate(src,pg,key)
                self.assertEqual({r["table"] for r in report},set(migrate_database.TABLES))
                self.assertTrue(all(r["rows"]==(4 if r["table"]=="native_workflow_run_steps" else 2 if r["table"] in ("data_tables","data_records") else 1) for r in report))
                pg.ensure_ready()
                self.assertEqual(database.read_marker(src)["phase"],"active")
                with self.assertRaises(RuntimeError):database.require_sqlite(src)
                self.assertEqual(pg.execute("SELECT draft_revision FROM apps WHERE id=?",("a",)).fetchone()[0],7)
                self.assertEqual(workflow_store.get(pg,workflow["id"]),published)
                self.assertEqual(workflow_runs.detail(pg,run["id"]),receipt)
                self.assertEqual(reusable_blocks.list_blocks(pg,"root"),[block])
                self.assertEqual(pg.execute("SELECT definition FROM reusable_block_versions WHERE block_id=?",(block["id"],)).fetchone()[0],definition)
                self.assertEqual(workflow_store.simulate(pg,workflow["id"],1,{"amount":1200})["output"],{"route":"manual review"})

                self.assertEqual(pg.execute("SELECT 1 FROM data_tables WHERE name=?",("inventory",)).fetchone()[0],1)
                self.assertEqual(pg.execute("SELECT submission_order FROM submissions").fetchone()[0],1)
                self.assertEqual(vault.Vault(pg,key).resolve(pg,{},"local")["token"],"fixture-secret")
                pg.commit()
                pg.execute("INSERT INTO audit_events(actor,role,action,status,peer) VALUES(?,?,?,?,?)",("new","admin","TEST",200,"local"));pg.commit()
                self.assertEqual(pg.execute("SELECT MAX(id) FROM audit_events").fetchone()[0],2)
                with self.assertRaises(ValueError):migrate_database.migrate(src,pg,key)
                pg.rollback()
                self.assertEqual(pg.execute("SELECT count(*) FROM apps").fetchone()[0],1)
                with database.maintenance_guard(src,dsn,schema):
                    with self.assertRaises(ValueError):migrate_database.rollback_verified(src,pg,key)
                    pg.rollback()
                self.assertEqual(database.read_marker(src)["phase"],"active")
                self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),before)
                self.assertEqual(key.read_bytes(),key_before)
            finally:pg.close()

    def test_verified_rollback_before_divergence(self):
        dsn=os.environ["NGEP_TEST_DATABASE_URL"];schema="ngep_rollback_"+os.urandom(6).hex()
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"studio.db";key=Path(tmp)/"key"
            c=database.connect(src)
            try:studio.initialize_schema(c,recover=False);vault.Vault(c,key);c.commit()
            finally:c.close()
            pg=database.Postgres(dsn,schema)
            try:
                with database.maintenance_guard(src,dsn,schema):
                    migrate_database.migrate(src,pg,key)
                    self.assertEqual(migrate_database.rollback_verified(src,pg,key)["status"],"rolled_back")
                self.assertIsNone(database.read_marker(src))
                database.require_sqlite(src)
                with self.assertRaises(RuntimeError):pg.ensure_ready()
            finally:pg.close()
