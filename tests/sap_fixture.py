from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from urllib.parse import urlsplit,parse_qs
V4="""<edmx:Edmx xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx" Version="4.0"><edmx:DataServices><Schema xmlns="http://docs.oasis-open.org/odata/ns/edm" Namespace="Demo" Alias="D"><EntityType Name="Material"><Key><PropertyRef Name="ID"/></Key><Property Name="ID" Type="Edm.String" Nullable="false"/><Property Name="Name" Type="Edm.String"/></EntityType><EntityContainer Name="Service"><EntitySet Name="Materials" EntityType="D.Material"/></EntityContainer></Schema></edmx:DataServices></edmx:Edmx>"""
V2="""<edmx:Edmx xmlns:edmx="http://schemas.microsoft.com/ado/2007/06/edmx" Version="1.0"><edmx:DataServices><Schema xmlns="http://schemas.microsoft.com/ado/2008/09/edm" Namespace="Demo"><EntityType Name="Material"><Key><PropertyRef Name="ID"/></Key><Property Name="ID" Type="Edm.String" Nullable="false"/><Property Name="Name" Type="Edm.String"/></EntityType><EntityContainer Name="Service"><EntitySet Name="Materials" EntityType="Demo.Material"/></EntityContainer></Schema></edmx:DataServices></edmx:Edmx>"""
class SAPFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        path=urlsplit(self.path).path
        if path.endswith("/$metadata"):
            body=(V2 if path.startswith("/v2/") else V4).encode();ctype="application/xml"
        elif path.endswith("/Materials"):
            q=parse_qs(urlsplit(self.path).query)
            if not 1<=int(q.get("$top",["0"])[0])<=50 or q.get("$select")!=["ID,Name"]:self.send_error(400);return
            rows=[{"ID":"M001","Name":"Fixture material","__metadata":{"uri":"private"},"secret":"not selected"}]
            data={"d":{"results":rows,"__next":"http://unsafe.example/"}} if path.startswith("/v2/") else {"value":rows,"@odata.nextLink":"http://unsafe.example/"}
            body=json.dumps(data).encode();ctype="application/json"
        else:self.send_error(404);return
        self.send_response(200);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
if __name__=="__main__":ThreadingHTTPServer(("127.0.0.1",8767),SAPFixture).serve_forever()
