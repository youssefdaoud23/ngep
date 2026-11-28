"""Read-only OData V2/V4 discovery against operator-configured SAP services."""
import base64, json, os, re, xml.etree.ElementTree as ET
from urllib.parse import urlencode
import api_designer

ALIAS=re.compile(r"[A-Za-z0-9_-]{1,64}")
ENTITY=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
SEGMENT=re.compile(r"[A-Za-z0-9_~.-]+")
def config():
    raw=json.loads(os.getenv("NGEP_SAP_SERVICES_JSON","{}") or "{}")
    if not isinstance(raw,dict) or len(raw)>20: raise ValueError("Invalid SAP service catalog")
    out={}
    for alias,p in raw.items():
        if not ALIAS.fullmatch(alias) or not isinstance(p,dict): raise ValueError("Invalid SAP service alias")
        origin=api_designer.origin(p.get("origin",""))
        root=p.get("service_path","")
        if not isinstance(root,str) or len(root)>1000 or not root.startswith("/") or root.startswith("//"):raise ValueError("Invalid SAP service path")
        root=root.rstrip("/")
        if not root or any(not SEGMENT.fullmatch(s) or s in (".","..") for s in root[1:].split("/")):raise ValueError("Invalid SAP service path segments")
        label=p.get("label",alias);version=p.get("version","auto")
        if not isinstance(label,str) or not label.strip() or len(label)>100 or version not in ("auto","v2","v4"):raise ValueError("Invalid SAP service label/version")
        token=p.get("token","");user=p.get("username","");password=p.get("password","");client=p.get("sap_client","")
        credential=p.get("credential_alias","")
        if not isinstance(credential,str) or (credential and not ALIAS.fullmatch(credential)):raise ValueError("Invalid SAP credential alias")
        if credential and (token or user or password):raise ValueError("Use either vault credential alias or direct credentials")
        if any(not isinstance(x,str) or len(x)>4096 or any(ord(ch)<32 for ch in x) for x in (token,user,password)):raise ValueError("Invalid SAP credentials")
        if token and (user or password) or bool(user)!=bool(password) or ":" in user:raise ValueError("Use either bearer token or username/password")
        if token and any(ord(ch)<33 or ord(ch)>126 for ch in token):raise ValueError("Invalid SAP token")
        if (token or user or credential) and not origin.startswith("https://"):raise ValueError("SAP credentials require HTTPS")
        if not isinstance(client,str) or (client and not re.fullmatch(r"\d{3}",client)):raise ValueError("Invalid SAP client")
        entities=p.get("entities")
        if entities is not None and (not isinstance(entities,list) or not 1<=len(entities)<=500 or any(not isinstance(x,str) or not ENTITY.fullmatch(x) for x in entities)):raise ValueError("Invalid SAP entity allowlist")
        out[alias]={"origin":origin,"root":root,"label":label.strip(),"version":version,"token":token,"username":user,"password":password,"client":client,"entities":entities,"credential_alias":credential}
    return out

def public_catalog(services):
    return [{"id":key,"label":p["label"],"version":p["version"]} for key,p in services.items()]

def fetch(service,suffix,query=None,xml=False):
    q=dict(query or {})
    if service["client"]:q["sap-client"]=service["client"]
    path=service["root"]+suffix+("?" + urlencode(q,safe="$") if q else "")
    headers={}
    if service["username"]:
        value=base64.b64encode((service["username"]+":"+service["password"]).encode("utf-8")).decode("ascii")
        headers["Authorization"]="Basic "+value
    token=service["token"]
    op={"name":"SAP OData read","origin":service["origin"],"method":"GET","path":path,"token_alias":"sap" if token else ""}
    result=api_designer.execute(op,None,(service["origin"],),{"sap":token} if token else {},timeout=20,deadline=35,internal_headers=headers,xml=xml,max_response=2097152 if xml else 524288)
    if not result["ok"]:raise ValueError("SAP service returned HTTP "+str(result["status"]))
    return result["data"]

def local(tag):return tag.rsplit("}",1)[-1]
def parse_metadata(xml):
    if not isinstance(xml,str) or len(xml)>2097152 or "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)",xml,re.I):raise ValueError("Unsafe or oversized OData metadata")
    try:root=ET.fromstring(xml)
    except ET.ParseError:raise ValueError("Invalid OData metadata XML") from None
    if local(root.tag)!="Edmx":raise ValueError("Expected an OData Edmx document")
    version="v4" if root.attrib.get("Version","").startswith("4") or "oasis-open.org" in root.tag else "v2"
    types={};aliases={};schemas=[]
    for el in root.iter():
        if local(el.tag)!="Schema":continue
        ns=el.get("Namespace","")
        if not ns:continue
        schemas.append((ns,el))
        if el.get("Alias"):aliases[el.get("Alias")]=ns
        for child in el:
            if local(child.tag)=="EntityType":
                name=child.get("Name")
                if name:types[ns+"."+name]=child
    def qualify(name):
        if not name:return ""
        prefix,sep,tail=name.rpartition(".")
        return aliases.get(prefix,prefix)+sep+tail if sep else name
    def properties(name,seen=None):
        seen=set() if seen is None else seen
        if name in seen or len(seen)>=20:raise ValueError("Cyclic or excessive OData type inheritance")
        node=types.get(name)
        if node is None:raise ValueError("Unknown OData entity type: "+name[:100])
        seen=seen|{name}
        cols=properties(qualify(node.get("BaseType")),seen) if node.get("BaseType") else []
        keys={p.get("Name") for k in node if local(k.tag)=="Key" for p in k if local(p.tag)=="PropertyRef"}
        for p in node:
            if local(p.tag)!="Property":continue
            n=p.get("Name");t=p.get("Type","")
            if n and ENTITY.fullmatch(n):
                cols.append({"name":n,"type":t[:150],"nullable":p.get("Nullable","true")!="false","key":n in keys})
        return cols
    entities=[];names=set()
    for ns,schema in schemas:
        for container in schema:
            if local(container.tag)!="EntityContainer":continue
            for item in container:
                if local(item.tag)!="EntitySet":continue
                name=item.get("Name","");typ=qualify(item.get("EntityType"))
                if not ENTITY.fullmatch(name):continue
                if name in names:raise ValueError("Ambiguous duplicate OData entity set")
                names.add(name)
                fields=properties(typ)
                if len(fields)>300:raise ValueError("Entity has too many fields")
                entities.append({"name":name,"type":typ,"fields":fields})
                if len(entities)>500:raise ValueError("Metadata contains more than 500 entity sets")
    return {"version":version,"entities":entities}

def metadata(service):
    m=parse_metadata(fetch(service,"/$metadata",xml=True))
    if service["version"]!="auto" and service["version"]!=m["version"]:raise ValueError("Configured OData version does not match metadata")
    if service["entities"] is not None:m["entities"]=[e for e in m["entities"] if e["name"] in service["entities"]]
    return m

def read(service,entity,top=50):
    if not isinstance(entity,str) or not ENTITY.fullmatch(entity):raise ValueError("Invalid OData entity set")
    if type(top) is not int or not 1<=top<=50:raise ValueError("SAP record limit must be 1–50")
    m=metadata(service);entry=next((e for e in m["entities"] if e["name"]==entity),None)
    if entry is None:raise ValueError("Entity set is not exposed by this configured service")
    fields=[f for f in entry["fields"] if f["type"].startswith("Edm.") and not f["type"].startswith("Edm.Stream")][:50]
    if not fields:raise ValueError("No supported scalar fields")
    data=fetch(service,"/"+entity,{"$top":str(top),"$format":"json","$select":",".join(f["name"] for f in fields)})
    if not isinstance(data,dict):raise ValueError("Unexpected OData JSON response")
    if m["version"]=="v4":rows=data.get("value");more=bool(data.get("@odata.nextLink") or data.get("@nextLink"))
    else:
        d=data.get("d")
        if not isinstance(d,dict):raise ValueError("Unexpected OData V2 response")
        rows=d.get("results");more=bool(d.get("__next"))
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows[:top]):raise ValueError("Unexpected OData entity records")
    names=[f["name"] for f in fields]
    clean=[]
    for r in rows[:top]:
        clean.append({k:(r.get(k) if type(r.get(k)) in (str,int,float,bool,type(None)) else None) for k in names})
    return {"entity":entity,"fields":fields,"records":clean,"has_more":more or len(rows)>top,"version":m["version"]}
