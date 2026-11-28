import json, os, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error, http.cookiejar, socket, http.client
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

class MockAPI(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith('/echo?'):
            from urllib.parse import parse_qs,urlsplit
            data=json.dumps(parse_qs(urlsplit(self.path).query)).encode();self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if self.path=='/redirect':
            self.send_response(302); self.send_header('Location','http://169.254.169.254/'); self.end_headers(); return
        data=json.dumps({'value':[{'name':'Sample'}]}).encode(); self.send_response(200); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    deliveries=[]
    def do_POST(self):
        data=self.rfile.read(int(self.headers.get('Content-Length','0')))
        if self.path in ("/workflow","/failure"):
            self.deliveries.append((self.path,self.headers.get("Idempotency-Key"),json.loads(data)))
        if self.path=="/api/chat":
            request=json.loads(data); prompt=request["messages"][-1]["content"]
            proposal={"name":"AI equipment","pages":[{"label":"Request","children":[{"type":"text","label":"Employee","required":True},{"type":"number","label":"Quantity","required":True}]}]}
            if "unsafe" in prompt: proposal["workflow"]=True
            reply=json.dumps({"message":{"content":json.dumps(proposal)},"done_reason":"stop"}).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(reply)));self.end_headers();self.wfile.write(reply);return
        if self.path=="/failure":
            self.send_response(503); self.end_headers(); return
        self.send_response(201); self.end_headers(); self.wfile.write(data)
    def log_message(self,*args): pass

class StudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.mock=ThreadingHTTPServer(("127.0.0.1",0),MockAPI)
        cls.mock_origin="http://127.0.0.1:"+str(cls.mock.server_port)
        threading.Thread(target=cls.mock.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.mock.server_close)
        cls.addClassCleanup(cls.mock.shutdown)
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
        cls.base=f"http://127.0.0.1:{port}"
        env=dict(os.environ,NGEP_DB=str(Path(cls.tmp.name)/"test.db"),NGEP_VAULT_KEY_FILE=str(Path(cls.tmp.name)/"key"),NGEP_ADMIN_USER="admin",NGEP_ADMIN_PASSWORD="test-password-only",PORT=str(port),NGEP_SECURE_COOKIE="false",N8N_WEBHOOK_URL="",N8N_WEBHOOK_TOKEN="",NGEP_ALLOWED_NETWORKS="192.168.1.0/24",NGEP_OIDC_JSON="",NGEP_SAP_SERVICES_JSON="",NGEP_AI_PROVIDERS_JSON="",NGEP_AI_OLLAMA_ORIGIN=cls.mock_origin,NGEP_AI_OLLAMA_MODEL="fixture-model",NGEP_AI_CLOUD_ORIGIN="",NGEP_AI_CLOUD_MODEL="",NGEP_AI_CLOUD_TOKEN="",NGEP_API_ALLOWED_ORIGINS=cls.mock_origin+",https://example.com",NGEP_API_TOKENS_JSON='{"sample":"test-token-only"}',NGEP_N8N_TARGETS_JSON=json.dumps({"test":{"url":cls.mock_origin+"/workflow"},"failure":{"url":cls.mock_origin+"/failure"}}))
        env["NGEP_SAP_DEMO"]="true"
        env["NGEP_DATABASE_URL"]=os.getenv("NGEP_TEST_DATABASE_URL","")
        env["NGEP_PG_SCHEMA"]="ngep_ci_"+os.urandom(6).hex()
        if env["NGEP_DATABASE_URL"]:
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"migrate_database.py"),"init","--confirm"],env=env,check=True,timeout=30)
        cls.proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/"studio.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.addClassCleanup(cls.stop)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if cls.proc.poll() is not None:raise RuntimeError("Fixture server exited: "+str(cls.proc.returncode))
            try:
                urllib.request.urlopen(cls.base+"/health",timeout=.2).close()
                return
            except OSError: time.sleep(.05)
        raise RuntimeError("Server did not start")
    @classmethod
    def stop(cls):
        cls.proc.terminate();cls.proc.wait(timeout=5)
    def request(self,path,body=None,csrf=None,expected=200):
        headers={}
        if body is not None: headers["Content-Type"]="application/json"
        if csrf: headers["X-CSRF-Token"]=csrf
        req=urllib.request.Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
        try: res=self.client.open(req,timeout=5)
        except urllib.error.HTTPError as e: res=e
        with res:
            payload=json.load(res)
            self.assertEqual(res.code,expected,str(payload))
            return payload
    def save_draft(self,path,schema,csrf,expected=200):
        revision=self.request(path)["revision"]
        return self.request(path,{**schema,"expected_revision":revision},csrf,expected)
    def publish(self,path,csrf,expected=200):
        revision=self.request(path)["revision"]
        return self.request(path+"/publish",{"expected_revision":revision},csrf,expected)
    def test_network_policy(self):
        from studio import parse_allowed_networks, allowed_peer, DEFAULT_NETWORKS
        defaults=parse_allowed_networks(DEFAULT_NETWORKS)
        for address in ("127.0.0.1","10.1.2.3","172.16.0.1","172.31.255.254","192.168.1.2"):
            self.assertTrue(allowed_peer(address,defaults),address)
        for address in ("8.8.8.8","100.64.0.1","172.32.0.1","169.254.1.2","::1","127.0.0.2"):
            self.assertFalse(allowed_peer(address,defaults),address)
        narrow=parse_allowed_networks("192.168.1.0/24")
        self.assertTrue(allowed_peer("192.168.1.4",narrow))
        self.assertFalse(allowed_peer("192.168.2.4",narrow))
        for bad in ("0.0.0.0/0","8.8.8.8/32","192.168.1.5/24","192.168.1.0/24,","::/0",""):
            with self.assertRaises(ValueError): parse_allowed_networks(bad)

    def test_http_network_boundary(self):
        port=int(self.base.rsplit(":",1)[1])
        for method,path,headers in (("GET","/health",{}),("GET","/",{"X-Forwarded-For":"192.168.1.4"}),("POST","/api/login",{"X-Real-IP":"127.0.0.1"})):
            conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5,source_address=("127.0.0.2",0))
            try:
                conn.request(method,path,headers=headers)
                response=conn.getresponse()
                self.assertEqual(response.status,403)
                response.read()
            finally: conn.close()
        for header in ("Forwarded","X-Forwarded-For","X-Real-IP","CF-Connecting-IP","True-Client-IP"):
            conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
            try:
                conn.request("GET","/health",headers={header:"192.168.1.2"})
                response=conn.getresponse()
                self.assertEqual(response.status,403)
                response.read()
            finally: conn.close()

    def test_complete_lifecycle(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/apps",expected=401)
        self.request("/api/login",{"user":"admin","password":"wrong"},expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        schema={"name":"Inventory","fields":[{"id":"qty","type":"number","label":"Quantity","required":True}],"workflow":True}
        self.request("/api/apps",schema,expected=403)
        ident=self.request("/api/apps",schema,csrf,201)["id"]
        p="/api/apps/"+ident
        self.request(p+"/runtime",expected=409)
        self.assertEqual(self.publish(p,csrf)["version"],1)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Inventory")
        self.request(p+"/submit",{"version":1,"values":{"qty":""}},csrf,400)
        self.request(p+"/submit",{"version":1,"values":{"qty":True}},csrf,400)
        self.request(p+"/submit",{"version":1,"values":{"qty":3,"extra":1}},csrf,400)
        self.assertEqual(self.request(p+"/submit",{"version":1,"values":{"qty":3}},csrf,201)["delivery"],"not_configured")
        schema["name"]="Updated"
        self.save_draft(p,schema,csrf)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Inventory")
        self.assertEqual(self.publish(p,csrf)["version"],2)
        self.request(p+"/submit",{"version":1,"values":{"qty":3}},csrf,409)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Updated")
        self.assertEqual(self.request(p+"/submissions")[0]["values"],{"qty":3})
        self.request("/api/logout",{},csrf)
        self.request("/api/apps",expected=401)

    def test_v2_nested_pages_and_legacy_upgrade(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        legacy={"name":"Legacy","fields":[{"id":"qty","type":"number","label":"Quantity","required":True}]}
        ident=self.request("/api/apps",legacy,csrf,201)["id"]
        p="/api/apps/"+ident
        self.publish(p,csrf)
        self.request(p+"/submit",{"version":1,"values":{"qty":7}},csrf,201)
        schema={"name":"Order","schema_version":2,"workflow":False,"pages":[
            {"id":"first","label":"Details","children":[{"id":"group","type":"section","label":"Details","children":[
                {"id":"qty","type":"number","label":"Quantity","required":True},
                {"id":"email","type":"email","label":"Email","required":True},
                {"id":"layout","type":"columns","label":"More","children":[{"id":"date","type":"date","label":"Date","required":True},{"id":"choice","type":"select","label":"Choice","options":["A","B"],"required":True}]}]}]},
            {"id":"second","label":"Confirm","children":[{"id":"explain","type":"paragraph","label":"Info","content":"Test"},{"id":"agree","type":"checkbox","label":"Confirm","required":True}]}]}
        self.save_draft(p,schema,csrf)
        self.assertIn("fields",self.request(p+"/runtime")["schema"])
        self.assertEqual(self.publish(p,csrf)["version"],2)
        self.assertEqual(self.request(p+"/runtime")["schema"]["pages"][1]["label"],"Confirm")
        values={"qty":2,"email":"sample@example.com","date":"2026-11-28","choice":"A","agree":True}
        for invalid in ({"choice":"C"},{"date":"2026-02-30"},{"email":"bad"},{"agree":False},{"qty":""},{"group":"bad"}):
            self.request(p+"/submit",{"version":2,"values":{**values,**invalid}},csrf,400)
        self.request(p+"/submit",{"version":2,"values":values},csrf,201)
        rows=self.request(p+"/submissions")
        self.assertEqual(rows[0]["values"],values)
        self.assertEqual(rows[1]["values"],{"qty":7})
        self.assertEqual(rows[1]["version"],1)

    def test_schema_limits(self):
        import copy
        from studio import validate_schema
        base={"name":"Test","schema_version":2,"pages":[{"id":"page","label":"Page","children":[{"id":"s","type":"select","label":"Choice","options":["A"]}]}]}
        for change in (
            lambda x:x["pages"].append(copy.deepcopy(x["pages"][0])),
            lambda x:x["pages"][0]["children"][0].update(options=["A","A"]),
            lambda x:x["pages"][0]["children"][0].update(children=[]),
            lambda x:x.update(fields=[]),
            lambda x:x.update(pages=[]),
            lambda x:x["pages"][0]["children"][0].update(id="page"),
        ):
            v=copy.deepcopy(base);change(v)
            with self.assertRaises(ValueError): validate_schema(v)
        deep=copy.deepcopy(base)
        nodes=deep["pages"][0]["children"]
        for i in range(4): nodes=[{"id":"group"+str(i),"label":"Group","type":"section","children":nodes}]
        deep["pages"][0]["children"]=nodes
        with self.assertRaises(ValueError): validate_schema(deep)

    def test_data_tables_binding_and_records(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/tables",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        definition={"name":"Inventory","columns":[{"key":"material","label":"Material","type":"text","required":True},{"key":"qty","label":"Quantity","type":"number","required":True},{"key":"active","label":"Active","type":"boolean","required":True}]}
        self.request("/api/tables",definition,expected=403)
        table=self.request("/api/tables",definition,csrf,201)["id"]
        self.request("/api/tables",definition,csrf,409)
        p="/api/tables/"+table
        self.request(p+"/records",{"values":{"material":"A","qty":True,"active":False}},csrf,400)
        rid=self.request(p+"/records",{"values":{"material":"A","qty":2,"active":False}},csrf,201)["id"]
        self.assertEqual(self.request(p+"/records")["records"][0]["values"]["active"],False)
        self.request(p+"/records/"+rid,{"revision":1,"values":{"material":"B","qty":3,"active":True}},csrf)
        self.request(p+"/records/"+rid,{"revision":1,"values":{"material":"C","qty":3,"active":True}},csrf,409)
        self.request(p+"/records/"+rid+"/archive",{"revision":2},csrf)
        self.assertEqual(self.request(p+"/records")["records"],[])
        schema={"name":"Bound inventory","schema_version":2,"pages":[{"id":"page","label":"Page","children":[
            {"id":"m","type":"text","label":"Material","required":True},
            {"id":"q","type":"number","label":"Quantity","required":True},
            {"id":"a","type":"checkbox","label":"Active"},
            {"id":"grid","type":"data_table","label":"Records","table_id":table}
        ]}],"data_binding":{"table_id":table,"mapping":{"m":"material","q":"qty"}}}
        aid=self.request("/api/apps",schema,csrf,201)["id"]
        ap="/api/apps/"+aid
        self.publish(ap,csrf,400)
        schema["data_binding"]["mapping"]["a"]="active"
        self.save_draft(ap,schema,csrf)
        self.assertEqual(self.publish(ap,csrf)["version"],1)
        self.assertEqual(self.request(ap+"/runtime")["schema"]["data_binding"],schema["data_binding"])
        invalid={"m":"   ","q":4,"a":False}
        self.request(ap+"/submit",{"version":1,"values":invalid},csrf,400)
        self.assertEqual(self.request(p+"/records")["records"],[])
        self.assertEqual(self.request(ap+"/submissions"),[])
        s=self.request(ap+"/submit",{"version":1,"values":{"m":"C","q":4,"a":False}},csrf,201)
        self.assertIsNotNone(s["record_id"])
        rows=self.request(p+"/records")["records"]
        self.assertEqual(rows[0]["id"],s["record_id"])
        self.assertEqual(rows[0]["values"],{"material":"C","qty":4,"active":False})
        self.assertEqual(len(self.request(ap+"/submissions")),1)
        self.assertEqual(self.request(ap+"/submissions")[0]["record_id"],s["record_id"])
        schema["data_binding"]["mapping"]["q"]="material"
        self.save_draft(ap,schema,csrf,400)

    def test_api_designer(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/connections",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        config=self.request("/api/connections/config")
        self.assertEqual(config,{"origins":[self.mock_origin,"https://example.com"],"token_aliases":["sample"]})
        op={"name":"Read sample","origin":self.mock_origin,"method":"GET","path":"/sample"}
        self.request("/api/connections",op,expected=403)
        for invalid in ({"origin":"http://169.254.169.254"},{"path":"//other/path"},{"token_alias":"sample"},{"method":"TRACE"}):
            self.request("/api/connections",{**op,**invalid},csrf,400)
        oid=self.request("/api/connections",op,csrf,201)["id"]
        self.request("/api/connections",op,csrf,409)
        result=self.request("/api/connections/"+oid+"/run",{"body":None},csrf)
        self.assertEqual(result["data"],{"value":[{"name":"Sample"}]})
        self.assertEqual(result["status"],200)
        self.request("/api/connections/"+oid+"/run",{"body":{}},csrf,400)
        redirect=self.request("/api/connections",{**op,"name":"Redirect","path":"/redirect"},csrf,201)["id"]
        self.assertEqual(self.request("/api/connections/"+redirect+"/run",{},csrf)["status"],302)
        post=self.request("/api/connections",{**op,"name":"Create sample","method":"POST"},csrf,201)["id"]
        self.request("/api/connections/"+post+"/run",{"body":{"a":1}},csrf,400)
        self.assertEqual(self.request("/api/connections/"+post+"/run",{"body":{"a":1},"confirm":True},csrf)["data"],{"a":1})
        schema={"name":"Live data","schema_version":2,"pages":[{"id":"p","label":"Page","children":[{"id":"r","type":"api_result","label":"Result","operation_id":post,"data_path":"value"}]}]}
        self.request("/api/apps",schema,csrf,400)
        schema["pages"][0]["children"][0]["operation_id"]=oid
        aid=self.request("/api/apps",schema,csrf,201)["id"]
        self.publish("/api/apps/"+aid,csrf)
        self.assertEqual(self.request("/api/apps/"+aid+"/runtime")["schema"]["pages"][0]["children"][0]["operation_id"],oid)

    def test_reusable_block_api(self):
        from test_reusable_blocks import fixture
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        data={"name":"Private contact block","schema":fixture(),"component_id":"group","confirm":True}
        self.request("/api/blocks",data,None,403)
        self.request("/api/blocks",{**data,"confirm":False},csrf,400)
        saved=self.request("/api/blocks",data,csrf,201)
        base="/api/blocks/"+saved["id"]
        self.assertIn(saved,self.request("/api/blocks"))
        first=self.request(base+"/instantiate",{"version":1,"confirm":True},csrf)
        self.assertEqual(first["count"],3)
        self.assertEqual(first["node"]["label"],"Contact")
        f=fixture();f["pages"][0]["children"][0]["label"]="Version two"
        new={"schema":f,"component_id":"group","expected_version":1,"confirm":True}
        self.request(base+"/versions",new,csrf,201)
        self.request(base+"/versions",new,csrf,409)
        self.assertEqual(self.request(base+"/instantiate",{"version":1,"confirm":True},csrf)["node"]["label"],"Contact")
        self.assertEqual(self.request(base+"/instantiate",{"version":2,"confirm":True},csrf)["node"]["label"],"Version two")
        for username,role in [("block-other-dev","developer"),("block-runtime-user","user")]:
            self.request("/api/admin/users",{"username":username,"password":"block-fixture-password","role":role},csrf,201)
        for username,role in [("block-other-dev","developer"),("block-runtime-user","user")]:
            self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            other=self.request("/api/login",{"user":username,"password":"block-fixture-password"})["csrf"]
            if role=="developer":self.assertEqual(self.request("/api/blocks"),[])
            else:self.request("/api/blocks",expected=403)
            status=404 if role=="developer" else 403
            self.request(base+"/versions",expected=status)
            self.request(base+"/versions",new,other,status)
            self.request(base+"/instantiate",{"version":1,"confirm":True},other,status)

    def test_saved_native_workflow_lifecycle(self):
        from test_native_workflow import fixture
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        base="/api/automation/workflows"
        before=self.request("/api/automation/jobs")
        graph=fixture()
        self.request(base,{"graph":graph},None,403)
        created=self.request(base,{"graph":graph},csrf,201)
        path=base+"/"+created["id"]
        self.assertEqual(created["draft_revision"],1)
        self.assertEqual(created["published"],0)
        self.assertEqual(self.request(path),created)
        self.assertIn(created["id"],[r["id"] for r in self.request(base)["workflows"]])
        self.request(path+"/publish",{"expected_revision":1,"confirm":False},csrf,400)
        first=self.request(path+"/publish",{"expected_revision":1,"confirm":True},csrf)
        self.assertEqual(first["published"],1)
        self.assertEqual(first["draft_revision"],2)
        self.request(path+"/publish",{"expected_revision":1,"confirm":True},csrf,409)
        changed=fixture();changed["name"]="Changed approval routing";changed["nodes"][1]["right"]["literal"]=2000
        self.request(path,{"graph":changed,"expected_revision":1},csrf,409)
        saved=self.request(path,{"graph":changed,"expected_revision":2},csrf)
        self.assertEqual(saved["draft_revision"],3)
        self.assertEqual(self.request(path+"/versions?version=1")["graph"],first["graph"])
        for version,expected in [(1,"manual review"),("draft","automatic")]:
            r=self.request(path+"/simulate",{"version":version,"inputs":{"amount":1200}},csrf)
            self.assertEqual(r["output"],{"route":expected})
            self.assertFalse(r["side_effects"])
        self.request(path+"/simulate",{"version":2,"inputs":{}},csrf,404)
        self.request(path+"/simulate",{"version":True,"inputs":{}},csrf,400)
        payload={"version":1,"inputs":{"amount":1200},"request_id":"c"*32,"confirm":True}
        self.request(path+"/runs",payload,None,403)
        self.request(path+"/runs",{**payload,"version":2},csrf,404)
        self.request(path+"/runs",{**payload,"confirm":False},csrf,400)
        run=self.request(path+"/runs",payload,csrf,201)
        self.assertEqual(self.request(path+"/runs",payload,csrf)["id"],run["id"])
        self.request(path+"/runs",{**payload,"inputs":{"amount":1}},csrf,409)
        endpoint="/api/automation/runs/"+run["id"]
        for _ in range(50):
            detail=self.request(endpoint)
            if detail["status"] in ("completed","failed"):break
            time.sleep(.1)
        self.assertEqual(detail["status"],"completed")
        self.assertEqual(detail["result"]["output"],{"route":"manual review"})
        self.assertEqual(len(detail["trace"]),4)
        self.assertIn(run["id"],[r["id"] for r in self.request("/api/automation/runs")["runs"]])
        catalog=self.request("/api/samples")
        self.assertEqual(len(catalog),4)
        self.request("/api/samples",{"sample":"purchase-request","confirm":False},csrf,400)
        inv=self.request("/api/samples",{"sample":"inventory-dashboard","confirm":True},csrf,201)
        ip="/api/apps/"+inv["id"]
        self.assertEqual(self.request(ip)["published"],0)
        self.publish(ip,csrf)
        metric={"version":1,"node_id":"total"}
        self.assertEqual(self.request(ip+"/widget",metric,csrf)["value"],190)
        self.request(ip+"/submit",{"version":1,"values":{"item":"Demo mouse","category":"Hardware","quantity":10}},csrf,201)
        self.assertEqual(self.request(ip+"/widget",metric,csrf)["value"],200)
        second=self.request(path+"/publish",{"expected_revision":3,"confirm":True},csrf)
        self.assertEqual(second["published"],2)
        self.assertEqual([r["version"] for r in self.request(path+"/versions")["versions"]],[2,1])
        self.assertEqual(self.request(path+"/versions?version=1")["graph"],first["graph"])
        self.assertEqual(before,self.request("/api/automation/jobs"))
        self.request("/api/admin/users",{"username":"saved-workflow-user","password":"workflow-fixture-password","role":"user"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"saved-workflow-user","password":"workflow-fixture-password"})["csrf"]
        self.request(base,expected=403)
        self.request(path,expected=403)
        self.request(path+"/versions",expected=403)
        self.request(path,{"graph":graph,"expected_revision":4},ucsrf,403)
        self.request(path+"/publish",{"expected_revision":4,"confirm":True},ucsrf,403)
        self.request(path+"/simulate",{"version":1,"inputs":{}},ucsrf,403)
        self.request(endpoint,expected=403)
        self.request(path+"/runs",payload,ucsrf,403)
        self.request("/api/samples",expected=403)
        self.request("/api/samples",{"sample":"purchase-request","confirm":True},ucsrf,403)


    def test_native_workflow_simulation_boundary(self):
        from test_native_workflow import fixture
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        payload={"graph":fixture(),"inputs":{"amount":1200}}
        before=self.request("/api/automation/jobs")
        self.request("/api/automation/simulate",payload,None,403)
        r=self.request("/api/automation/simulate",payload,csrf)
        self.assertEqual(r["output"],{"route":"manual review"})
        self.assertFalse(r["side_effects"])
        self.assertEqual(before,self.request("/api/automation/jobs"))
        self.assertEqual(self.request("/api/automation/simulate",{**payload,"inputs":{}},csrf)["status"],"failed")
        self.request("/api/automation/simulate",{**payload,"confirm":True},csrf,400)
        self.request("/api/admin/users",{"username":"workflow-runtime","password":"workflow-test-password","role":"user"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"workflow-runtime","password":"workflow-test-password"})["csrf"]
        self.request("/api/automation/simulate",payload,ucsrf,403)

    def test_workflow_outbox(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/automation/jobs",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        self.assertEqual({t["alias"] for t in self.request("/api/automation/targets")},{"test","failure"})
        schema={"name":"Workflow test","schema_version":2,"workflow":True,"workflow_target":"test","pages":[{"id":"page","label":"Page","children":[{"id":"f","type":"text","label":"Value","required":True}]}]}
        ident=self.request("/api/apps",schema,csrf,201)["id"]
        p="/api/apps/"+ident
        self.publish(p,csrf)
        s=self.request(p+"/submit",{"version":1,"values":{"f":"hello"}},csrf,201)
        self.assertEqual(s["delivery"],"queued")
        job="/api/automation/jobs/"+s["job_id"]
        def wait_for(path,status,attempts):
            for _ in range(100):
                j=self.request(path)
                if j["status"]==status and j["attempts"]==attempts:return j
                time.sleep(.1)
            self.fail("Job did not reach "+status)
        j=wait_for(job,"delivered",1)
        self.assertEqual(j["history"][0]["outcome"],"delivered")
        self.assertEqual(self.request(p+"/submissions")[0]["delivery"],"delivered")
        self.assertIn(("/workflow",s["job_id"],{"app_id":ident,"version":1,"submission_id":s["id"],"values":{"f":"hello"}}),MockAPI.deliveries)
        self.request(job+"/retry",{"confirm":True},csrf,400)
        schema["workflow_target"]="failure"
        self.save_draft(p,schema,csrf);self.publish(p,csrf)
        s=self.request(p+"/submit",{"version":2,"values":{"f":"again"}},csrf,201)
        job="/api/automation/jobs/"+s["job_id"]
        wait_for(job,"uncertain",1)
        self.request(job+"/retry",{},csrf,400)
        self.request(job+"/retry",{"confirm":True},csrf)
        wait_for(job,"uncertain",2)
        calls=[x for x in MockAPI.deliveries if x[1]==s["job_id"]]
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0],calls[1])
        self.assertEqual(len(self.request(job)["history"]),2)

    def test_sap_requires_configured_service(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/sap/services",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        self.assertEqual([s for s in self.request("/api/sap/services") if not s.get("demo")],[])
        self.request("/api/sap/services/unknown/metadata",expected=404)
        schema={"name":"SAP draft","schema_version":2,"pages":[{"id":"page","label":"Page","children":[{"id":"sap","type":"sap_result","label":"SAP","service":"unknown","entity":"Materials"}]}]}
        r=self.request("/api/apps",schema,csrf,201)
        self.publish("/api/apps/"+r["id"],csrf,400)

    def test_ai_application_generation(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/ai/config",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        self.assertEqual(self.request("/api/ai/config")[0]["model"],"fixture-model")
        body={"provider":"ollama","prompt":"Create an equipment request"}
        self.request("/api/ai/generate",body,expected=403)
        before=len(self.request("/api/apps"));tables=len(self.request("/api/tables"))
        self.request("/api/ai/generate",{"provider":"unknown","prompt":body["prompt"]},csrf,400)
        self.request("/api/ai/generate",{**body,"prompt":"Generate unsafe workflow"},csrf,400)
        result=self.request("/api/ai/generate",body,csrf)
        schema=result["schema"]
        self.assertEqual(len(self.request("/api/apps")),before)
        self.assertEqual(len(self.request("/api/tables")),tables)
        self.assertFalse(schema["workflow"])
        self.assertEqual(len(result["columns"]),2)
        create={"schema":schema,"create_table":True,"table_name":"AI equipment records"}
        self.request("/api/ai/create",create,csrf,400)
        self.request("/api/ai/create",{**create,"confirm":True,"schema":{**schema,"workflow":True}},csrf,400)
        r=self.request("/api/ai/create",{**create,"confirm":True},csrf,201)
        self.request("/api/ai/create",{**create,"confirm":True},csrf,409)
        self.assertEqual(len(self.request("/api/apps")),before+1)
        self.assertEqual(len(self.request("/api/tables")),tables+1)
        p="/api/apps/"+r["id"]
        self.request(p+"/runtime",expected=409)
        self.publish(p,csrf)
        children=schema["pages"][0]["children"]
        s=self.request(p+"/submit",{"version":1,"values":{children[0]["id"]:"Alice",children[1]["id"]:3}},csrf,201)
        self.assertIsNotNone(s["record_id"])
        self.assertEqual(self.request("/api/tables/"+r["table_id"]+"/records")["records"][0]["values"],{"employee":"Alice","quantity":3})

    def test_identity_scoped_runtime(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        table=self.request("/api/tables",{"name":"Role table","columns":[{"key":"value","label":"Value","type":"text","required":False}]},csrf,201)["id"]
        self.request("/api/tables/"+table+"/records",{"values":{"value":"Assigned data"}},csrf,201)
        schema={"name":"Role app","schema_version":2,"pages":[{"id":"p","label":"Page","children":[{"id":"f","type":"text","label":"Input"},{"id":"w","type":"data_table","label":"Records","table_id":table}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"]
        other=self.request("/api/apps",{"name":"Private app","fields":[]},csrf,201)["id"]
        self.publish("/api/apps/"+aid,csrf);self.publish("/api/apps/"+other,csrf)
        uid=self.request("/api/admin/users",{"username":"runtime-test","password":"runtime-password-only","role":"user"},csrf,201)["id"]
        self.request("/api/admin/users/"+uid,{"revision":1,"role":"user","enabled":True,"grants":[aid]},csrf)
        admin=self.client
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        login=self.request("/api/login",{"user":"runtime-test","password":"runtime-password-only"})
        self.assertEqual(login["role"],"user");usercsrf=login["csrf"]
        self.assertEqual([x["id"] for x in self.request("/api/apps")],[aid])
        self.request("/api/apps/"+other+"/runtime",expected=404)
        for route in ("/api/admin/users","/api/admin/audit","/api/tables","/api/connections","/api/sap/services","/api/automation/jobs","/api/apps/"+aid,"/api/apps/"+aid+"/submissions"):
            self.request(route,expected=403)
        self.request("/api/apps/"+aid+"/publish",{},usercsrf,403)
        self.request("/api/apps/"+aid+"/widget",{"version":1,"node_id":"w"},expected=403)
        self.request("/api/apps/"+aid+"/widget",{"version":1,"node_id":"fake"},usercsrf,404)
        self.request("/api/apps/"+aid+"/widget",{"version":2,"node_id":"w"},usercsrf,409)
        r=self.request("/api/apps/"+aid+"/widget",{"version":1,"node_id":"w","table_id":"ignored"},usercsrf)
        self.assertEqual(r["result"]["records"][0]["values"]["value"],"Assigned data")
        self.request("/api/apps/"+aid+"/submit",{"version":1,"values":{"f":"yes"}},usercsrf,201)
        runtime=self.client;self.client=admin
        self.request("/api/admin/users/"+uid,{"revision":2,"role":"user","enabled":False,"grants":[aid]},csrf)
        self.client=runtime;self.request("/api/apps",expected=401)
        self.client=admin
        rows=self.request("/api/admin/users");self.assertNotIn("password_hash",json.dumps(rows))
        for _ in range(20):
            audit=self.request("/api/admin/audit")["events"]
            if any(x["actor"]=="runtime-test" and x["status"]==403 for x in audit):break
            time.sleep(.05)
        self.assertTrue(any(x["actor"]=="runtime-test" and x["status"]==403 for x in audit))
        self.assertNotIn("runtime-password-only",json.dumps(audit))
        self.request("/api/admin/users",{"username":"admin","password":"duplicate-password","role":"admin"},csrf,400)

    def test_vault_provider_lifecycle(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        body={"alias":"saved-local","kind":"ollama","origin":self.mock_origin,"model":"fixture-model","label":"Saved local","credential_action":"clear","enabled":True}
        rev=self.request("/api/admin/providers",body,csrf)["revision"]
        self.assertEqual(rev,1)
        self.assertIn("saved-local",[p["id"] for p in self.request("/api/ai/config")])
        self.request("/api/admin/providers/saved-local/test",{"confirm":True},csrf)
        self.request("/api/admin/providers",body,csrf,400)
        cloud={"alias":"saved-cloud","kind":"anthropic","model":"fixture","label":"Cloud","credential_action":"replace","token":"secret-test-key-123"}
        self.request("/api/admin/providers",cloud,csrf)
        catalog=self.request("/api/admin/providers")
        self.assertNotIn("secret-test-key-123",json.dumps(catalog))
        self.assertTrue(next(p for p in catalog if p["id"]=="saved-cloud")["has_token"])
        self.request("/api/ai/generate",{"provider":"saved-cloud","prompt":"Create a test form"},csrf,400)
        self.request("/api/admin/providers",{**cloud,"revision":1,"credential_action":"keep","kind":"compatible","origin":"https://example.com"},csrf,400)
        self.request("/api/admin/providers",{**cloud,"revision":1,"credential_action":"replace","token":"rotated-test-key-456"},csrf)
        self.request("/api/admin/providers/saved-cloud/remove",{"confirm":True,"revision":2},csrf)
        self.request("/api/admin/providers",{**body,"revision":1,"enabled":False},csrf)
        self.assertNotIn("saved-local",[p["id"] for p in self.request("/api/ai/config")])
        self.request("/api/admin/providers/saved-local/test",{"confirm":True},csrf,400)
        self.request("/api/admin/providers/saved-local/remove",{"confirm":True,"revision":2},csrf)
        self.request("/api/admin/providers",{**body,"alias":"ollama"},csrf,400)

    def test_integration_credential_api(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        data=self.request("/api/admin/credentials")
        self.assertIn("https://example.com",[b["binding"] for b in data["bindings"]])
        body={"alias":"rest-managed","kind":"rest_bearer","binding":"https://example.com","token":"managed-secret","enabled":True}
        self.request("/api/admin/credentials",{**body,"binding":"https://other.example"},csrf,400)
        self.request("/api/admin/credentials",body,csrf)
        self.assertNotIn("managed-secret",json.dumps(self.request("/api/admin/credentials")))
        self.assertIn("rest-managed",self.request("/api/connections/config")["token_aliases"])
        op={"name":"Managed secure operation","origin":"https://example.com","method":"GET","path":"/items","token_alias":"rest-managed"}
        self.request("/api/connections",op,csrf,201)
        self.request("/api/admin/credentials",{**body,"revision":1,"enabled":False,"credential_action":"keep"},csrf)
        self.assertNotIn("rest-managed",self.request("/api/connections/config")["token_aliases"])

    def test_visual_schema_and_atomic_revision(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        schema={"name":"Design test","schema_version":2,"theme":{"palette":"forest","density":"compact","width":"wide"},"pages":[{"id":"p","label":"Page","layout":"grid","children":[{"id":"choice","type":"radio","label":"Priority","options":["Normal","High"],"required":True},{"id":"switch","type":"switch","label":"Confirm","required":True},{"id":"time","type":"time","label":"Time"},{"id":"url","type":"url","label":"URL"},{"id":"notice","type":"callout","label":"Notice","content":"Text","tone":"success","width":"full"}]}]}
        ident=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+ident
        self.assertEqual(self.request(p)["revision"],1)
        self.request(p,schema,csrf,400)
        self.request(p,{**schema,"expected_revision":1,"publish":True},csrf)
        self.assertEqual(self.request(p)["revision"],2)
        self.request(p,{**schema,"name":"Stale","expected_revision":1},csrf,409)
        self.assertEqual(self.request(p+"/runtime")["schema"]["theme"],schema["theme"])
        self.assertEqual(self.request(p+"/runtime")["schema"]["pages"][0]["layout"],"grid")
        good={"choice":"Normal","switch":True,"time":"13:25","url":"https://example.com"}
        for invalid in ({"choice":"Other"},{"switch":False},{"time":"25:00"},{"url":"javascript:alert(1)"}):
            self.request(p+"/submit",{"version":1,"values":{**good,**invalid}},csrf,400)
        self.request(p+"/submit",{"version":1,"values":good},csrf,201)
        self.request(p,{**schema,"expected_revision":2,"theme":{"palette":"invalid"}},csrf,400)
        self.assertEqual(self.request(p)["revision"],2)

    def test_analytics_widgets(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        table=self.request("/api/tables",{"name":"Analytics table","columns":[{"key":"category","label":"Category","type":"text"},{"key":"amount","label":"Amount","type":"number"}]},csrf,201)["id"]
        for category,amount in [("A",3),("A",4),("B",9)]:self.request("/api/tables/"+table+"/records",{"values":{"category":category,"amount":amount}},csrf,201)
        route="/api/tables/"+table+"/analytics"
        self.assertEqual(self.request(route,{"kind":"live_metric","aggregation":"sum","value_column":"amount"},csrf)["value"],16)
        self.assertEqual(self.request(route,{"kind":"bar_chart","aggregation":"count","group_by":"category"},csrf)["groups"],[{"label":"A","value":2},{"label":"B","value":1}])
        self.request(route,{"kind":"live_metric","aggregation":"sum","value_column":"category"},csrf,400)
        schema={"name":"Analytics app","schema_version":2,"pages":[{"id":"p","label":"Dashboard","children":[{"id":"m","type":"live_metric","label":"Total","table_id":table,"aggregation":"sum","value_column":"amount"}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid;self.publish(p,csrf)
        self.assertEqual(self.request(p+"/widget",{"version":1,"node_id":"m","value_column":"category"},csrf)["value"],16)
        self.request(p+"/submit",{"version":1,"values":{}},csrf,400)

    def test_business_rules_server_authority(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        fields=[{"id":"kind","type":"select","label":"Kind","options":["Simple","Other"],"required":True},{"id":"details","type":"text","label":"Details","required":True},{"id":"qty","type":"number","label":"Quantity"},{"id":"approved","type":"switch","label":"Approved"}]
        rules=[{"effect":"show_when","target":"details","when":{"field":"kind","op":"eq","value":"Other"}},{"effect":"require_when","target":"approved","when":{"field":"qty","op":"gte","value":10}},{"effect":"reject_when","when":{"field":"qty","op":"lt","value":0},"message":"Quantity must be positive"},{"effect":"workflow_when","when":{"field":"qty","op":"gte","value":10}}]
        schema={"name":"Rules app","schema_version":2,"workflow":True,"workflow_target":"test","pages":[{"id":"page","label":"Page","children":fields}],"rules":rules}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid;self.publish(p,csrf)
        def submit(values,expected=201):return self.request(p+"/submit",{"version":1,"values":values},csrf,expected)
        self.assertEqual(submit({"kind":"Simple","details":"malicious hidden data","qty":2,"approved":False})["delivery"],"skipped")
        self.assertEqual(self.request(p+"/submissions")[0]["values"]["details"],"")
        submit({"kind":"Other","qty":2},400)
        submit({"kind":"Simple","qty":10,"approved":False},400)
        self.assertEqual(submit({"kind":"Simple","qty":-1},400)["error"],"Quantity must be positive")
        self.assertEqual(submit({"kind":"Other","details":"Reason","qty":10,"approved":True})["delivery"],"queued")
        self.request("/api/apps",{**schema,"rules":rules+[{"effect":"hide_when","target":"kind","when":{"field":"qty","op":"gt","value":1}}]},csrf,400)

    def test_scoped_query_binding(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        op={"name":"Search fixture","origin":self.mock_origin,"method":"GET","path":"/echo?fixed=yes","query_parameters":["q"]}
        oid=self.request("/api/connections",op,csrf,201)["id"]
        self.request("/api/connections",{**op,"name":"Invalid query","query_parameters":["fixed"]},csrf,400)
        self.request("/api/connections/"+oid+"/run",{"query":{"fixed":"no"}},csrf,400)
        schema={"name":"Query form","schema_version":2,"pages":[{"id":"p","label":"Search","children":[{"id":"query","type":"text","label":"Query"},{"id":"result","type":"api_result","label":"Result","operation_id":oid,"parameter_bindings":{"q":"query"}},{"id":"btn","type":"action_button","label":"Reset","action":"reset"}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid;self.publish(p,csrf)
        data=self.request(p+"/widget",{"version":1,"node_id":"result","parameters":{"query":"a&fixed=no"}},csrf)["data"]
        self.assertEqual(data,{"fixed":["yes"],"q":["a&fixed=no"]})
        self.request(p+"/widget",{"version":1,"node_id":"result","parameters":{"other":"secret"}},csrf,400)

    def test_launchpad_published_metadata_and_favorites(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        schema={"name":"Launchpad app","schema_version":2,"pages":[{"id":"p","label":"Page","children":[]}],"launchpad":{"category":"Operations","description":"Published description","icon":"inventory"}}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid
        self.assertNotIn(aid,[x["id"] for x in self.request("/api/launchpad")])
        self.publish(p,csrf)
        self.save_draft(p,{**schema,"name":"Private draft rename","launchpad":{"description":"private draft"}},csrf)
        row=next(a for a in self.request("/api/launchpad") if a["id"]==aid)
        self.assertEqual(row["description"],"Published description");self.assertEqual(row["name"],"Launchpad app")
        self.request("/api/launchpad/"+aid+"/favorite",{"favorite":True},csrf)
        self.assertTrue(next(a for a in self.request("/api/launchpad") if a["id"]==aid)["favorite"])
        uid=self.request("/api/admin/users",{"username":"launchpad-test","password":"launchpad-password","role":"user"},csrf,201)["id"]
        self.request("/api/admin/users/"+uid,{"revision":1,"role":"user","enabled":True,"grants":[aid]},csrf)
        admin=self.client;self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        token=self.request("/api/login",{"user":"launchpad-test","password":"launchpad-password"})["csrf"]
        self.assertEqual(self.request("/api/launchpad"),[{**row,"favorite":False}])
        self.request("/api/launchpad/"+"0"*24+"/favorite",{"favorite":True},token,404)
        self.request("/api/launchpad/"+aid+"/favorite",{"favorite":True},expected=403)
        self.request("/api/launchpad/"+aid+"/favorite",{"favorite":True},token)
        self.assertTrue(self.request("/api/launchpad")[0]["favorite"])
        self.client=admin
        self.request("/api/admin/users/"+uid,{"revision":2,"role":"user","enabled":True,"grants":[]},csrf)

    def test_agent_scoped_proposals_and_stdio(self):
        import asyncio
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        schema={"name":"Agent fixture","schema_version":2,"pages":[{"id":"p","label":"Page","children":[{"id":"f","type":"text","label":"Name"}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid
        other=self.request("/api/apps",{**schema,"name":"Not assigned"},csrf,201)["id"]
        self.publish(p,csrf);draft=self.request(p)
        key=self.request("/api/admin/agents",{"label":"Test MCP","mode":"propose","days":1,"apps":[aid]},csrf,201)
        read_key=self.request("/api/admin/agents",{"label":"Read MCP","mode":"read","days":1,"apps":[aid]},csrf,201)
        self.assertNotIn(key["token"],json.dumps(self.request("/api/admin/agents")))
        def agent(route,body=None,expected=200,token=key["token"]):
            req=urllib.request.Request(self.base+route,data=None if body is None else json.dumps(body).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+token})
            try:res=urllib.request.urlopen(req,timeout=5)
            except urllib.error.HTTPError as e:res=e
            with res:self.assertEqual(res.code,expected);return json.load(res)
        prefix="/api/agent/apps/"
        self.assertEqual([x["id"] for x in agent("/api/agent/apps")],[aid])
        agent(prefix+other+"/draft",expected=404)
        agent("/api/admin/users",expected=401)
        updated={**schema,"name":"Proposed name"}
        proposal={"schema":updated,"expected_revision":draft["revision"],"summary":"Rename example","confirm":True}
        agent(prefix+aid+"/proposal",proposal,403,read_key["token"])
        agent(prefix+aid+"/proposal",{**proposal,"schema":{**updated,"workflow":True}},400)
        agent(prefix+aid+"/proposal",{**proposal,"confirm":False},400)
        # Real stdio session using official MCP SDK, not a mocked protocol.
        token_file=Path(self.tmp.name)/"mcp-token";token_file.write_text(key["token"]);token_file.chmod(0o600)
        async def exercise():
            params=StdioServerParameters(command=sys.executable,args=[str(Path(__file__).resolve().parents[1]/"ngep_mcp.py")],env={**os.environ,"NGEP_AGENT_URL":self.base,"NGEP_AGENT_TOKEN_FILE":str(token_file)})
            async with stdio_client(params) as (reader,writer):
                async with ClientSession(reader,writer) as session:
                    await session.initialize()
                    self.assertEqual({t.name for t in (await session.list_tools()).tools},{"list_apps","read_draft","propose_draft"})
                    listed=await session.call_tool("list_apps",{});self.assertFalse(listed.isError)
                    self.assertIn(aid,json.dumps(listed.model_dump(mode="json")))
                    denied=await session.call_tool("read_draft",{"application_id":other});self.assertTrue(denied.isError)
                    result=await session.call_tool("propose_draft",{"application_id":aid,"expected_revision":draft["revision"],"schema":updated,"summary":"Rename from stdio","confirm":True})
                    self.assertFalse(result.isError)
        asyncio.run(exercise())
        self.assertEqual(self.request(p)["draft"]["name"],schema["name"])
        pending=self.request("/api/agent-proposals")["proposals"]
        pid=next(x["id"] for x in pending if x["summary"]=="Rename from stdio")
        self.request("/api/agent-proposals/"+pid,{"action":"accept","confirm":True},csrf)
        self.assertEqual(self.request(p)["draft"]["name"],updated["name"])
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],schema["name"])
        agent(prefix+aid+"/proposal",proposal,400)
        self.request("/api/admin/agents/"+key["id"]+"/revoke",{"confirm":True},csrf)
        agent("/api/agent/apps",expected=401)
        token_file.unlink()

    def test_relations_schema_evolution_and_queries(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        customers=self.request("/api/tables",{"name":"Relation customers","columns":[{"key":"name","label":"Name","type":"text","required":True}]},csrf,201)["id"]
        cp="/api/tables/"+customers
        alpha=self.request(cp+"/records",{"values":{"name":"Alpha"}},csrf,201)["id"]
        beta=self.request(cp+"/records",{"values":{"name":"Beta"}},csrf,201)["id"]
        orders=self.request("/api/tables",{"name":"Relation orders","columns":[{"key":"name","label":"Order","type":"text"},{"key":"amount","label":"Amount","type":"number"}]},csrf,201)["id"]
        op="/api/tables/"+orders
        old=self.request(op+"/records",{"values":{"name":"Old","amount":1}},csrf,201)["id"]
        col={"key":"customer","label":"Customer","type":"relation","target_table":customers,"target_label":"name","required":False}
        self.request(op+"/schema",{"expected_revision":1,"column":{**col,"required":True}},csrf,400)
        self.assertEqual(self.request(op+"/schema",{"expected_revision":1,"column":col},csrf)["schema_revision"],2)
        self.request(op+"/schema",{"expected_revision":1,"column":{"key":"note","label":"Note","type":"text"}},csrf,409)
        self.assertEqual(self.request(op+"/records")["records"][0]["values"],{"name":"Old","amount":1})
        self.request(op+"/records",{"values":{"name":"Invalid","amount":5,"customer":old}},csrf,400)
        rid=self.request(op+"/records",{"values":{"name":"New","amount":10,"customer":alpha}},csrf,201)["id"]
        self.request(op+"/records",{"values":{"name":"Newer","amount":20,"customer":beta}},csrf,201)
        result=self.request(op+"/query",{"filters":[{"column":"amount","operator":"gte","value":10}],"sort":{"column":"amount","direction":"desc"}},csrf)
        self.assertEqual([r["values"]["amount"] for r in result["records"]],[20,10])
        result=self.request(op+"/query",{"filters":[{"column":"customer","operator":"eq","value":alpha},{"column":"name","operator":"contains","value":"New"}]},csrf)
        self.assertEqual([r["id"] for r in result["records"]],[rid])
        self.request(op+"/query",{"filters":[{"column":"amount","operator":"contains","value":"10"}]},csrf,400)
        self.request(cp+"/records/"+alpha+"/archive",{"revision":1},csrf,409)
        self.request(op+"/records/"+rid,{"revision":1,"values":{"name":"New","amount":10,"customer":None}},csrf)
        self.request(cp+"/records/"+alpha+"/archive",{"revision":1},csrf)
        self.request(op+"/records",{"values":{"name":"Invalid","customer":alpha}},csrf,400)
        self.assertEqual(len(self.request(op+"/query",{"filters":[{"column":"customer","operator":"empty"}]},csrf)["records"]),2)

    def test_published_grid_column_projection(self):
        from data_query import published_projection
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        tid=self.request("/api/tables",{"name":"Pinned grid table","columns":[{"key":"public","label":"Public","type":"text"}]},csrf,201)["id"]
        tp="/api/tables/"+tid
        schema={"name":"Pinned grid","schema_version":2,"pages":[{"id":"p","label":"Page","children":[{"id":"g","type":"data_table","label":"Grid","table_id":tid}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"];ap="/api/apps/"+aid
        self.publish(ap,csrf)
        self.request(tp+"/schema",{"expected_revision":1,"column":{"key":"private","label":"Internal notes","type":"text"}},csrf)
        self.request(tp+"/records",{"values":{"public":"Visible","private":"Never expose without republishing"}},csrf,201)
        uid=self.request("/api/admin/users",{"username":"grid-projection","password":"grid-projection-password","role":"user"},csrf,201)["id"]
        self.request("/api/admin/users/"+uid,{"revision":1,"role":"user","enabled":True,"grants":[aid]},csrf)
        admin=self.client;self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"grid-projection","password":"grid-projection-password"})["csrf"]
        data=self.request(ap+"/widget",{"version":1,"node_id":"g","visible_columns":["private"]},ucsrf)
        self.assertEqual([c["key"] for c in data["table"]["columns"]],["public"])
        self.assertEqual(data["result"]["records"][0]["values"],{"public":"Visible"})
        self.assertNotIn("Never expose",json.dumps(data))
        self.request(tp+"/query",{"filters":[]},ucsrf,403)
        self.client=admin
        table=self.request(tp);result=self.request(tp+"/records")
        legacy=published_projection(table,result,{})
        self.assertEqual(legacy["result"]["records"][0]["values"],{"public":"Visible"})
        self.publish(ap,csrf)
        data=self.request(ap+"/widget",{"version":2,"node_id":"g"},csrf)
        self.assertEqual(data["result"]["records"][0]["values"]["private"],"Never expose without republishing")

    def test_sap_demo_transactions(self):
        import secrets
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        p="/api/admin/sap-demo"
        self.assertTrue(any(x.get("demo") for x in self.request("/api/sap/services")))
        def body(operation,values,**extra):return {"request_id":secrets.token_hex(16),"entity":"Materials","operation":operation,"values":values,"confirm":True,**extra}
        create=body("create",{"ID":"LAB1","Name":"Created","Quantity":8})
        self.request(p+"/write",{**create,"confirm":False},csrf,400)
        self.assertEqual(self.request(p+"/write",create,csrf)["status"],"succeeded")
        self.assertEqual(self.request(p+"/write",create,csrf)["status"],"succeeded")
        self.request(p+"/write",{**create,"values":{**create["values"],"Quantity":9}},csrf,400)
        preview=self.request(p+"/preview",{"entity":"Materials","key":"LAB1"},csrf)
        update=body("update",{"Name":"Updated","Quantity":9},key="LAB1",etag=preview["etag"])
        self.assertEqual(self.request(p+"/write",update,csrf)["status"],"succeeded")
        stale={**update,"request_id":secrets.token_hex(16)}
        self.assertEqual(self.request(p+"/write",stale,csrf)["status"],"conflict")
        self.assertEqual(self.request(p+"/preview",{"entity":"Materials","key":"LAB1"},csrf)["record"]["Quantity"],9)
        self.assertEqual(sum(r["id"]==create["request_id"] for r in self.request(p+"/history")),1)
        self.request("/api/sap/services/ngep-demo/write",create,csrf,404)
        self.request("/api/admin/users",{"username":"sap-lab-developer","password":"test-developer-password","role":"developer"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        dcsrf=self.request("/api/login",{"user":"sap-lab-developer","password":"test-developer-password"})["csrf"]
        self.request(p+"/write",create,dcsrf,403)
        self.assertFalse(any(x.get("demo") for x in self.request("/api/sap/services")))

    def test_idempotent_offline_sync(self):
        import secrets
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        login=self.request("/api/login",{"user":"admin","password":"test-password-only"})
        csrf=login["csrf"];scope=login["offline_scope"]
        self.assertEqual(self.request("/api/session")["offline_scope"],scope)
        schema={"name":"Offline form","schema_version":2,"pages":[{"id":"p","label":"Page","children":[{"id":"f","label":"Note","type":"text","required":True}]}]}
        aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid
        self.publish(p,csrf)
        b={"version":1,"values":{"f":"offline test"},"request_id":secrets.token_hex(16),"offline_scope":scope}
        first=self.request(p+"/submit",b,csrf,201)
        self.assertEqual(self.request(p+"/submit",b,csrf),first)
        self.request(p+"/submit",{**b,"values":{"f":"changed"}},csrf,400)
        self.request(p+"/submit",{**b,"request_id":secrets.token_hex(16),"offline_scope":"0"*64},csrf,400)
        self.publish(p,csrf)
        self.assertEqual(self.request(p+"/submit",b,csrf),first)
        self.request(p+"/submit",{**b,"request_id":secrets.token_hex(16)},csrf,409)
        self.assertEqual(len(self.request(p+"/submissions")),1)
        uid=self.request("/api/admin/users",{"username":"offline-other","password":"offline-other-password","role":"user"},csrf,201)["id"]
        self.request("/api/admin/users/"+uid,{"revision":1,"role":"user","enabled":True,"grants":[aid]},csrf)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        other=self.request("/api/login",{"user":"offline-other","password":"offline-other-password"})
        self.assertNotEqual(other["offline_scope"],scope)
        self.request(p+"/submit",b,other["csrf"],400)
        self.request(p+"/submit",{**b,"offline_scope":other["offline_scope"]},other["csrf"],400)

    def test_packages_and_version_rollback(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        t=self.request("/api/tables",{"name":"Package inventory","columns":[{"key":"name","label":"Name","type":"text"}]},csrf,201)["id"]
        self.request("/api/tables/"+t+"/records",{"values":{"name":"Never include customer data"}},csrf,201)
        schema={"name":"Packaged app","schema_version":2,"workflow":True,"pages":[{"id":"p","label":"Page","children":[{"id":"f","type":"text","label":"Name"},{"id":"g","type":"data_table","label":"Grid","table_id":t}]}],"data_binding":{"table_id":t,"mapping":{"f":"name"}}}
        a=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+a
        self.publish(p,csrf)
        package=self.request(p+"/package?version=1")
        self.assertEqual(package,self.request(p+"/package?version=1"))
        self.assertFalse(package["schema"]["workflow"]);self.assertNotIn("Never include customer data",json.dumps(package))
        self.assertEqual(package["requirements"],[{"kind":"workflow"}])
        bad={**package,"sha256":"0"*64}
        self.request("/api/packages/import",{"name":"Imported app","package":bad,"confirm":True},csrf,400)
        self.request("/api/packages/import",{"name":"Imported app","package":package,"confirm":False},csrf,400)
        imported=self.request("/api/packages/import",{"name":"Imported app","package":package,"confirm":True},csrf,201)
        draft=self.request("/api/apps/"+imported["id"])
        new_table=draft["draft"]["data_binding"]["table_id"]
        self.assertNotEqual(new_table,t);self.assertEqual(draft["published"],0)
        self.assertEqual(self.request("/api/tables/"+new_table+"/records")["records"],[])
        self.request("/api/packages/import",{"name":"Imported app","package":package,"confirm":True},csrf,400)
        self.save_draft(p,{**schema,"name":"Changed app"},csrf);self.publish(p,csrf)
        history=self.request(p+"/versions");self.assertEqual([v["version"] for v in history["versions"]],[2,1])
        before=self.request(p+"/versions?version=1")["schema"]
        self.request(p+"/rollback",{"version":1,"expected_revision":1,"confirm":True},csrf,409)
        r=self.request(p+"/rollback",{"version":1,"expected_revision":history["revision"],"confirm":True},csrf)
        self.assertEqual(r["version"],3)
        self.assertEqual(self.request(p+"/runtime")["schema"],before)
        self.assertEqual(self.request(p+"/versions?version=1")["schema"],before)
        uid=self.request("/api/admin/users",{"username":"package-runtime","password":"test-package-password","role":"user"},csrf,201)["id"]
        self.request("/api/admin/users/"+uid,{"revision":1,"role":"user","enabled":True,"grants":[a]},csrf)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"package-runtime","password":"test-package-password"})["csrf"]
        self.request(p+"/package",expected=403)
        self.request(p+"/rollback",{"version":1,"expected_revision":r["revision"],"confirm":True},ucsrf,403)
        self.request("/api/packages/import",{"name":"Forbidden","package":package,"confirm":True},ucsrf,403)

    def test_readiness_and_diagnostics(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertEqual(self.request("/ready"),{"status":"ready"})
        self.request("/api/admin/diagnostics",expected=401)
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        report=self.request("/api/admin/diagnostics")
        self.assertTrue(report["ready"]);self.assertIn(report["database"],("sqlite","postgresql"))
        self.assertGreater(report["process"]["requests"],0)
        self.assertNotIn("test-password-only",json.dumps(report))
        self.request("/api/admin/users",{"username":"diag-user","password":"diag-test-password","role":"developer"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request("/api/login",{"user":"diag-user","password":"diag-test-password"})
        self.request("/api/admin/diagnostics",expected=403)

    def test_migration_review_and_role_boundary(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        src='<mvc:View xmlns:mvc="sap.ui.core.mvc" xmlns="sap.m"><Page id="page" title="Fixture"><Input id="field"/><Text text="Synthetic source"/></Page></mvc:View>'
        payload={"name":"Migrated XML fixture","source":src}
        before=len(self.request("/api/apps"))
        report=self.request("/api/migration/analyze",payload,csrf)
        self.assertIsNotNone(report["candidate"]);self.assertEqual(len(self.request("/api/apps")),before)
        create={**payload,"confirm":True,"source_sha256":report["source_sha256"],"review_sha256":report["review_sha256"]}
        self.request("/api/migration/create",{**create,"name":"Unreviewed name"},csrf,400)
        self.request("/api/migration/create",{k:v for k,v in create.items() if k!="review_sha256"},csrf,400)
        self.request("/api/migration/create",{**create,"source":src.replace("Synthetic source","Changed")},csrf,400)
        self.request("/api/migration/create",{**create,"confirm":False},csrf,400)
        result=self.request("/api/migration/create",create,csrf,201)
        draft=self.request("/api/apps/"+result["id"])
        self.assertEqual(draft["published"],0);self.assertEqual(draft["draft"],report["candidate"])
        blocked={**payload,"source":src.replace('<Input id="field"/>','<Input id="field" value="{model>/value}"/>')}
        r=self.request("/api/migration/analyze",blocked,csrf);self.assertIsNone(r["candidate"])
        self.request("/api/migration/create",{**blocked,"confirm":True,"source_sha256":r["source_sha256"]},csrf,400)
        self.assertEqual(len(self.request("/api/apps")),before+1)
        self.request("/api/admin/users",{"username":"migration-runtime","password":"migration-test-password","role":"user"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"migration-runtime","password":"migration-test-password"})["csrf"]
        self.request("/api/migration/analyze",payload,ucsrf,403)
        self.request("/api/migration/create",create,ucsrf,403)

    def test_json_ingress_rejects_ambiguous_and_nonportable_requests(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        before=len(self.request("/api/apps"))
        for raw in (b'{"name":"first","name":"second","fields":[]}', b'{"name":"bad","fields":[],"extra":1e999}', b'{"name":"bad\\u0000","fields":[]}', b'{"name":"bad\\ud800","fields":[]}', b'{"name":"bad","fields":[],"extra":'+b'['*70+b'0'+b']'*70+b'}', b'{"name":"bad","fields":[],"extra":NaN}', b'{"name":"\xff","fields":[]}'):
            with self.subTest(raw=raw[:80]):
                req=urllib.request.Request(self.base+"/api/apps",data=raw,headers={"Content-Type":"application/json","X-CSRF-Token":csrf})
                with self.assertRaises(urllib.error.HTTPError) as error:self.client.open(req,timeout=5)
                with error.exception as response:
                    self.assertEqual(response.code,400);self.assertIn("error",json.load(response))
        self.assertEqual(len(self.request("/api/apps")),before)
        self.request("/api/apps",{"name":"Valid Unicode 😀","fields":[]},csrf,201)
        self.assertEqual(len(self.request("/api/apps")),before+1)

    def test_read_only_data_dashboard_cannot_submit(self):
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        tid=self.request("/api/tables",{"name":"Read-only dashboard fixture","columns":[{"key":"name","label":"Name","type":"text"}]},csrf,201)["id"]
        oid=self.request("/api/connections",{"name":"Read-only dashboard API fixture","origin":self.mock_origin,"method":"GET","path":"/echo"},csrf,201)["id"]
        for widget in ({"id":"w","type":"data_table","label":"Grid","table_id":tid},{"id":"w","type":"api_result","label":"API","operation_id":oid}):
            schema={"name":"Read-only "+widget["type"],"schema_version":2,"workflow":True,"workflow_target":"test","pages":[{"id":"p","label":"Page","children":[widget]}]}
            aid=self.request("/api/apps",schema,csrf,201)["id"];p="/api/apps/"+aid
            self.publish(p,csrf)
            self.request(p+"/widget",{"version":1,"node_id":"w"},csrf)
            self.request(p+"/submit",{"version":1,"values":{}},csrf,400)
            self.assertEqual(self.request(p+"/submissions"),[])

    def test_literal_multiview_review_and_create(self):
        from test_migration_bundle import bundle, VIEW
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        payload={"archive_b64":bundle([("A.view.xml",VIEW),("B.view.xml",VIEW)]),"convert_views":True,"name":"Combined fixture"}
        before=len(self.request("/api/apps"))
        report=self.request("/api/migration/analyze",payload,csrf)
        self.assertEqual(report["candidate"]["name"],payload["name"])
        self.assertEqual(len(report["candidate"]["pages"]),2)
        self.assertEqual(len(self.request("/api/apps")),before)
        create={**payload,"confirm":True,"source_sha256":report["source_sha256"],"review_sha256":report["review_sha256"]}
        self.request("/api/migration/create",{**create,"name":"Unreviewed name"},csrf,400)
        self.request("/api/migration/create",{k:v for k,v in create.items() if k!="review_sha256"},csrf,400)
        self.request("/api/migration/create",{**create,"confirm":False},csrf,400)
        self.request("/api/migration/create",{**create,"archive_b64":bundle([("C.view.xml",VIEW)])},csrf,400)
        self.request("/api/migration/create",{**create,"convert_views":False},csrf,400)
        blocked={**payload,"archive_b64":bundle([("A.view.xml",VIEW),("manifest.json","{}")])}
        r=self.request("/api/migration/analyze",blocked,csrf)
        self.assertIsNone(r["candidate"])
        self.request("/api/migration/create",{**blocked,"confirm":True,"source_sha256":r["source_sha256"]},csrf,400)
        self.assertEqual(len(self.request("/api/apps")),before)
        result=self.request("/api/migration/create",create,csrf,201)
        draft=self.request("/api/apps/"+result["id"])
        self.assertEqual(draft["published"],0)
        self.assertEqual(draft["draft"],report["candidate"])

    def test_planet9_literal_conversion(self):
        from test_planet9_conversion import fixture
        from test_planet9_inventory import encode
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        payload={"planet9_b64":encode(fixture()),"convert_planet9":True,"name":"Planet9 fixture"}
        before=len(self.request("/api/apps"))
        report=self.request("/api/migration/analyze",payload,csrf)
        self.assertIsNotNone(report["candidate"])
        create={**payload,"confirm":True,"source_sha256":report["source_sha256"],"review_sha256":report["review_sha256"]}
        self.request("/api/migration/create",{**create,"name":"Changed"},csrf,400)
        self.request("/api/migration/create",{**create,"convert_planet9":False},csrf,400)
        self.request("/api/migration/create",{**create,"confirm":False},csrf,400)
        self.request("/api/migration/create",{**create,"review_sha256":None},csrf,400)
        self.request("/api/migration/analyze",{**payload,"convert_planet9":"true"},csrf,400)
        f=fixture();f["app"]["objects"][0]["script"]="unsupported event"
        blocked={**payload,"planet9_b64":encode(f)}
        r=self.request("/api/migration/analyze",blocked,csrf)
        self.assertIsNone(r["candidate"])
        self.request("/api/migration/create",{**blocked,"confirm":True,"source_sha256":r["source_sha256"],"review_sha256":None},csrf,400)
        self.assertEqual(len(self.request("/api/apps")),before)
        created=self.request("/api/migration/create",create,csrf,201)
        draft=self.request("/api/apps/"+created["id"])
        self.assertEqual(draft["draft"],report["candidate"])
        self.assertEqual(draft["published"],0)

    def test_planet9_upload_read_only(self):
        from test_planet9_inventory import fixture, encode
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        payload={"planet9_b64":encode(fixture())}
        before=len(self.request("/api/apps"))
        report=self.request("/api/migration/analyze",payload,csrf)
        self.assertEqual(report["format"],"planet9-base64-app-inventory-v1")
        self.assertEqual(report["planet9_inventory"]["metrics"]["objects"],3)
        self.assertIsNone(report["candidate"])
        self.assertIsNone(report["review_sha256"])
        self.request("/api/migration/create",{**payload,"confirm":True,"source_sha256":report["source_sha256"]},csrf,400)
        self.request("/api/migration/analyze",{**payload,"source":"<x/>"},csrf,400)
        self.request("/api/migration/analyze",payload,None,403)
        self.assertEqual(len(self.request("/api/apps")),before)

    def test_zip_migration_inventory_read_only(self):
        from test_migration_bundle import bundle, VIEW
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=self.request("/api/login",{"user":"admin","password":"test-password-only"})["csrf"]
        payload={"archive_b64":bundle([("Main.view.xml",VIEW),("Main.controller.js","fetch('/private')")])}
        before=len(self.request("/api/apps"))
        r=self.request("/api/migration/analyze",payload,csrf)
        self.assertEqual(r["format"],"generic-ui5-zip-inventory-v1")
        self.assertEqual(len(r["files"]),2);self.assertIsNone(r["candidate"])
        self.request("/api/migration/create",{**payload,"confirm":True,"source_sha256":r["source_sha256"]},csrf,400)
        self.request("/api/migration/analyze",{**payload,"source":VIEW},csrf,400)
        self.request("/api/migration/analyze",{"archive_b64":"invalid"},csrf,400)
        self.request("/api/migration/analyze",payload,None,403)
        self.assertEqual(len(self.request("/api/apps")),before)
        self.request("/api/admin/users",{"username":"zip-runtime","password":"zip-test-password","role":"user"},csrf,201)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        ucsrf=self.request("/api/login",{"user":"zip-runtime","password":"zip-test-password"})["csrf"]
        self.request("/api/migration/analyze",payload,ucsrf,403)

if __name__=="__main__": unittest.main()
