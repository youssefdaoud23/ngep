import json, os, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error, http.cookiejar, socket
from pathlib import Path

class StudioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
        cls.base=f"http://127.0.0.1:{port}"
        env=dict(os.environ,DXP_DB=str(Path(cls.tmp.name)/"test.db"),DXP_ADMIN_USER="admin",DXP_ADMIN_PASSWORD="test-password-only",PORT=str(port),DXP_SECURE_COOKIE="false",N8N_WEBHOOK_URL="",N8N_WEBHOOK_TOKEN="")
        cls.proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/"studio.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.addClassCleanup(cls.stop)
        for _ in range(100):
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
            self.assertEqual(res.code,expected)
            return json.load(res)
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
        self.assertEqual(self.request(p+"/publish",{},csrf)["version"],1)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Inventory")
        self.request(p+"/submit",{"version":1,"values":{"qty":""}},csrf,400)
        self.request(p+"/submit",{"version":1,"values":{"qty":True}},csrf,400)
        self.request(p+"/submit",{"version":1,"values":{"qty":3,"extra":1}},csrf,400)
        self.assertEqual(self.request(p+"/submit",{"version":1,"values":{"qty":3}},csrf,201)["delivery"],"not_configured")
        schema["name"]="Updated"
        self.request(p,schema,csrf)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Inventory")
        self.assertEqual(self.request(p+"/publish",{},csrf)["version"],2)
        self.request(p+"/submit",{"version":1,"values":{"qty":3}},csrf,409)
        self.assertEqual(self.request(p+"/runtime")["schema"]["name"],"Updated")
        self.assertEqual(self.request(p+"/submissions")[0]["values"],{"qty":3})
        self.request("/api/logout",{},csrf)
        self.request("/api/apps",expected=401)

if __name__=="__main__": unittest.main()
