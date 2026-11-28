"""Admin-only synthetic transaction foundation, no real SAP writes."""
import hashlib,http.cookiejar,json,re
from urllib.request import Request
import api_designer,sap_demo
ETAG=re.compile(r'(?:W/)?"[!#-~]{1,120}"')
REQUEST=re.compile(r"[a-f0-9]{32}")
def initialize(c,recover=True):
    c.execute("""CREATE TABLE IF NOT EXISTS sap_write_receipts(id TEXT PRIMARY KEY,actor TEXT NOT NULL,service TEXT NOT NULL,entity TEXT NOT NULL,operation TEXT NOT NULL,request_hash TEXT NOT NULL,status TEXT NOT NULL,http_status INTEGER,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    if recover:c.execute("UPDATE sap_write_receipts SET status='uncertain' WHERE status='running'")
def canonical(body):
    entity=body.get("entity");operation=body.get("operation");key=body.get("key");etag=body.get("etag");values=body.get("values");rid=body.get("request_id")
    if body.get("confirm") is not True or not isinstance(rid,str) or not REQUEST.fullmatch(rid):raise ValueError("Explicit confirmation and valid request ID required")
    if entity!="Materials" or operation not in ("create","update"):raise ValueError("Unsupported demo entity or operation")
    sap_demo.validate_values(values)
    if operation=="create":
        if set(values)!={"ID","Name","Quantity"} or key is not None or etag is not None:raise ValueError("Create requires ID, Name and Quantity")
    elif "ID" in values or not isinstance(key,str) or not sap_demo.KEY.fullmatch(key) or not isinstance(etag,str) or not ETAG.fullmatch(etag):raise ValueError("Update requires an exact record key and ETag; key changes prohibited")
    return {"request_id":rid,"entity":entity,"operation":operation,"key":key,"etag":etag,"values":values}
def exchange(service,path,method="GET",data=None,headers=None,jar=None):
    # Only the server-owned simulator object may enter this module.
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}",service["origin"]) or service["root"]!="/demo" or service["version"]!="v4" or any(service.get(k) for k in ("username","password","token","credential_alias")):raise ValueError("Transactions restricted to local simulator")
    full=service["root"]+path;request=Request(service["origin"]+full,method=method)
    if jar is not None:jar.add_cookie_header(request)
    selected={}
    def capture(response):
        if jar is not None:jar.extract_cookies(response,request)
        for name in ("X-CSRF-Token","ETag"):
            value=response.getheader(name)
            if value:selected[name]=value
    op={"name":"Synthetic SAP transaction","origin":service["origin"],"method":method,"path":full,"token_alias":""}
    result=api_designer.execute(op,data,(service["origin"],),{},timeout=5,deadline=8,internal_headers={**dict(request.header_items()),**(headers or {})},response_observer=capture)
    return result,selected
def preview(service,entity,key):
    if entity!="Materials" or not isinstance(key,str) or not sap_demo.KEY.fullmatch(key):raise ValueError("Invalid material key")
    r,h=exchange(service,"/Materials('"+key+"')")
    etag=h.get("ETag")
    if not r["ok"] or not isinstance(r["data"],dict) or not isinstance(etag,str) or not ETAG.fullmatch(etag):raise ValueError("Record or ETag unavailable")
    return {"record":{k:r["data"].get(k) for k in ("ID","Name","Quantity")},"etag":etag}
def execute(service,body):
    jar=http.cookiejar.CookieJar()
    try:
        r,h=exchange(service,"/",headers={"X-CSRF-Token":"Fetch"},jar=jar)
        token=h.get("X-CSRF-Token")
        if not r["ok"] or not token or not re.fullmatch(r"[!-~]{1,256}",token) or not list(jar):return "rejected",r["status"]
    except Exception:return "rejected",None
    headers={"X-CSRF-Token":token};path="/Materials";method="POST"
    if body["operation"]=="update":
        path+="('"+body["key"]+"')";method="PATCH";headers["If-Match"]=body["etag"]
    try:r,_=exchange(service,path,method,body["values"],headers,jar)
    except Exception:return "uncertain",None
    status=r["status"]
    if 200<=status<300:return "succeeded",status
    if status in (409,412):return "conflict",status
    if status in (400,401,403,404,405,415,422):return "rejected",status
    return "uncertain",status
def reserve(c,actor,alias,body):
    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    old=c.execute("SELECT * FROM sap_write_receipts WHERE id=?",(body["request_id"],)).fetchone()
    if old:
        if old["actor"]!=actor or old["service"]!=alias or old["request_hash"]!=digest:raise ValueError("Request ID already used for another transaction")
        return public(old)
    c.execute("INSERT INTO sap_write_receipts(id,actor,service,entity,operation,request_hash,status) VALUES(?,?,?,?,?,?,?)",(body["request_id"],actor,alias,body["entity"],body["operation"],digest,"running"))
    return None
def public(row):
    return {k:row[k] for k in ("id","service","entity","operation","status","http_status","created")}
def complete(c,rid,status,http_status):
    c.execute("UPDATE sap_write_receipts SET status=?,http_status=? WHERE id=? AND status='running'",(status,http_status,rid))
    return public(c.execute("SELECT * FROM sap_write_receipts WHERE id=?",(rid,)).fetchone())
def history(c):
    return [public(r) for r in c.execute("SELECT * FROM sap_write_receipts ORDER BY created DESC,id DESC LIMIT 100")]
