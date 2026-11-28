"""Isolated synthetic OData V4 service. No real SAP credentials or destination."""
import json,re,secrets,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
ALIAS="ngep-demo"
KEY=re.compile(r"[A-Za-z0-9_-]{1,64}")
METADATA="""<edmx:Edmx xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx" Version="4.0"><edmx:DataServices><Schema xmlns="http://docs.oasis-open.org/odata/ns/edm" Namespace="NGEP"><EntityType Name="Material"><Key><PropertyRef Name="ID"/></Key><Property Name="ID" Type="Edm.String" Nullable="false"/><Property Name="Name" Type="Edm.String" Nullable="false"/><Property Name="Quantity" Type="Edm.Int32" Nullable="false"/></EntityType><EntityContainer Name="Service"><EntitySet Name="Materials" EntityType="NGEP.Material"/></EntityContainer></Schema></edmx:DataServices></edmx:Edmx>"""
def validate_values(data):
    if not isinstance(data,dict) or not data or set(data)-{"ID","Name","Quantity"}:raise ValueError("Invalid writable fields")
    if "ID" in data and (not isinstance(data["ID"],str) or not KEY.fullmatch(data["ID"])):raise ValueError("Invalid material ID")
    if "Name" in data and (not isinstance(data["Name"],str) or not 1<=len(data["Name"].strip())<=200):raise ValueError("Invalid material name")
    if "Quantity" in data and (type(data["Quantity"]) is not int or not 0<=data["Quantity"]<=1000000):raise ValueError("Invalid material quantity")
    return data
class Demo(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(5)
    def respond(self,status,data=None,headers=(),xml=False):
        body=b"" if data is None else data.encode() if xml else json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type","application/xml" if xml else "application/json")
        self.send_header("Content-Length",str(len(body)))
        for k,v in headers:self.send_header(k,v)
        self.end_headers()
        if body:self.wfile.write(body)
    def err(self,status):return self.respond(status,{"error":{"code":str(status)}})
    def entity(self):
        m=re.fullmatch(r"/demo/Materials\('([A-Za-z0-9_-]{1,64})'\)",urlsplit(self.path).path)
        return m.group(1) if m else None
    def auth(self):
        match=re.search(r"(?:^|;\s*)NGEPDEMO=([a-f0-9]{32})(?:;|$)",self.headers.get("Cookie",""))
        entry=self.server.sessions.get(match.group(1)) if match else None
        return bool(entry and entry[1]>time.monotonic() and secrets.compare_digest(entry[0],self.headers.get("X-CSRF-Token","")))
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=="/demo/$metadata":return self.respond(200,METADATA,xml=True)
        if path=="/demo/":
            headers=[]
            if self.headers.get("X-CSRF-Token")=="Fetch":
                with self.server.lock:
                    now=time.monotonic();self.server.sessions={k:v for k,v in self.server.sessions.items() if v[1]>now}
                    if len(self.server.sessions)>=1000:return self.err(503)
                    sid=secrets.token_hex(16);token=secrets.token_hex(24);self.server.sessions[sid]=(token,now+120)
                headers=[("X-CSRF-Token",token),("Set-Cookie","NGEPDEMO="+sid+"; Path=/demo/; HttpOnly")]
            return self.respond(200,{"value":[{"name":"Materials"}]},headers)
        with self.server.lock:
            if path=="/demo/Materials":
                try:top=int(parse_qs(urlsplit(self.path).query).get("$top",["50"])[0])
                except ValueError:return self.err(400)
                if not 1<=top<=50:return self.err(400)
                return self.respond(200,{"value":[dict(r[0]) for r in self.server.rows.values()][:top]})
            key=self.entity()
            if key in self.server.rows:
                row,rev=self.server.rows[key];return self.respond(200,row,[("ETag",'"'+str(rev)+'"')])
        return self.err(404)
    def values(self):
        n=int(self.headers.get("Content-Length","0"))
        if not 0<n<=65536:raise ValueError()
        return validate_values(json.loads(self.rfile.read(n)))
    def do_POST(self):
        if urlsplit(self.path).path!="/demo/Materials":return self.err(404)
        try:data=self.values()
        except (ValueError,TypeError):return self.err(400)
        with self.server.lock:
            if not self.auth():return self.err(403)
            if set(data)!={"ID","Name","Quantity"}:return self.err(400)
            if data["ID"] in self.server.rows:return self.err(409)
            if len(self.server.rows)>=1000:return self.err(429)
            self.server.rows[data["ID"]]=(data,1);return self.respond(201,data,[("ETag",'"1"')])
    def do_PATCH(self):
        key=self.entity()
        try:data=self.values()
        except (ValueError,TypeError):return self.err(400)
        with self.server.lock:
            if not self.auth():return self.err(403)
            if "ID" in data:return self.err(400)
            if key not in self.server.rows:return self.err(404)
            row,rev=self.server.rows[key]
            if self.headers.get("If-Match")!='"'+str(rev)+'"':return self.err(412)
            self.server.rows[key]=({**row,**data},rev+1);return self.respond(204)
def start():
    server=ThreadingHTTPServer(("127.0.0.1",0),Demo)
    server.lock=threading.Lock();server.sessions={};server.rows={"M001":({"ID":"M001","Name":"Synthetic material","Quantity":12},1)}
    threading.Thread(target=server.serve_forever,daemon=True,name="sap-demo").start()
    return server,{"origin":"http://127.0.0.1:"+str(server.server_port),"root":"/demo","version":"v4","client":"","username":"","password":"","token":"","entities":["Materials"],"label":"NGEP SAP simulator (synthetic data)","credential_alias":""}
