"""Operator-allowlisted, direct REST transport. No client-controlled headers or redirects."""
import http.client, ipaddress, json, os, re, socket, ssl, time
from urllib.parse import urlsplit,parse_qsl,urlencode

METHODS={"GET","POST","PUT","PATCH","DELETE"}
MAX_RESPONSE=262144
QUERY_KEY=re.compile(r"[A-Za-z_$][A-Za-z0-9_.$-]{0,63}")

def origin(raw):
    if not isinstance(raw,str) or not raw or len(raw)>300 or any(ord(ch)<33 or ord(ch)>126 for ch in raw):
        raise ValueError("Invalid API origin")
    p=urlsplit(raw)
    if p.scheme not in ("http","https") or not p.hostname or p.username is not None or p.password is not None or p.path not in ("","/") or p.query or p.fragment:
        raise ValueError("Use an HTTP(S) origin without a path, credentials or query")
    host=p.hostname.lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}",host): raise ValueError("Use an IPv4 address or DNS name")
    port=p.port if p.port is not None else (443 if p.scheme=="https" else 80)
    if not 1<=port<=65535: raise ValueError("Invalid port")
    return p.scheme+"://"+host+(":"+str(port) if port!=(443 if p.scheme=="https" else 80) else "")

def config():
    origins=tuple(dict.fromkeys(origin(v.strip()) for v in os.getenv("NGEP_API_ALLOWED_ORIGINS","").split(",") if v.strip()))
    tokens=json.loads(os.getenv("NGEP_API_TOKENS_JSON","{}") or "{}")
    if not isinstance(tokens,dict) or any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",k) or not isinstance(v,str) or not v or len(v)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in v) for k,v in tokens.items()):
        raise ValueError("Invalid API token configuration")
    return origins,tokens

def validate_operation(body,origins,tokens):
    name,method,path=body.get("name"),body.get("method"),body.get("path")
    if not isinstance(name,str) or not name.strip() or len(name)>100: raise ValueError("Invalid operation name")
    if not isinstance(method,str) or method not in METHODS: raise ValueError("Invalid HTTP method")
    dest=origin(body.get("origin"))
    if dest not in origins: raise ValueError("Origin is not operator-approved")
    if not isinstance(path,str) or not path.startswith("/") or path.startswith("//") or len(path)>2048 or "\\" in path or "#" in path or any(ord(ch)<33 or ord(ch)>126 for ch in path):
        raise ValueError("Use a relative URL path beginning with / (encode spaces)")
    token=body.get("token_alias","")
    if not isinstance(token,str) or (token and token not in tokens): raise ValueError("Unknown token alias")
    if token and not dest.startswith("https://"): raise ValueError("Bearer tokens require HTTPS")
    if token and isinstance(tokens[token],dict) and tokens[token]["origin"]!=dest:raise ValueError("Credential is not approved for this origin")
    keys=body.get("query_parameters",[])
    if not isinstance(keys,list) or len(keys)>12 or any(not isinstance(k,str) or not QUERY_KEY.fullmatch(k) for k in keys) or len(set(keys))!=len(keys):raise ValueError("Invalid allowed query parameters")
    if keys and method!="GET":raise ValueError("Dynamic query parameters require GET")
    fixed={k for k,v in parse_qsl(urlsplit(path).query,keep_blank_values=True,max_num_fields=100)}
    if fixed.intersection(keys):raise ValueError("Dynamic parameters cannot replace fixed query parameters")
    result={"name":name.strip(),"origin":dest,"method":method,"path":path,"token_alias":token}
    if keys:result["query_parameters"]=keys
    return result

def query_path(op,query):
    if query is None:return op["path"]
    if op["method"]!="GET" or not isinstance(query,dict) or set(query)-set(op.get("query_parameters",[])):raise ValueError("Query parameters are not approved for this operation")
    values={}
    for key,value in query.items():
        if type(value) is bool:values[key]="true" if value else "false"
        elif type(value) in (str,int,float) and len(str(value))<=500 and not isinstance(value,float) or type(value) is float and -1e15<=value<=1e15:
            if type(value) in (int,float) and not -1e15<=value<=1e15:raise ValueError("Invalid numeric query value")
            if isinstance(value,str) and len(value)>500:raise ValueError("Query value too long")
            if value!="":values[key]=str(value)
        else:raise ValueError("Invalid query parameter value")
    if not values:return op["path"]
    path=op["path"]+("&" if "?" in op["path"] else "?")+urlencode(values)
    if len(path)>2048:raise ValueError("Resolved query exceeds URL size limit")
    return path

def safe_address(value):
    a=ipaddress.IPv4Address(value)
    # Explicitly approved RFC1918/loopback or public IPv4 only; no metadata/link-local,
    # multicast, unspecified, carrier-grade NAT or other reserved ranges.
    return not (a.is_multicast or a.is_unspecified or a.is_link_local or a.is_reserved) and (a.is_global or a.is_loopback or any(a in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))

def execute(op,body,origins,tokens,timeout=8,deadline=15,internal_headers=None,xml=False,max_response=MAX_RESPONSE,form=False,query=None,response_observer=None):
    op=validate_operation(op,origins,tokens)
    method=op["method"]
    request_path=query_path(op,query)
    if method=="GET" and body is not None: raise ValueError("GET does not accept a body")
    if body is not None and not isinstance(body,(dict,list)): raise ValueError("JSON request body must be an object or array")
    if form and (not isinstance(body,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in body.items())):raise ValueError("Invalid form body")
    if form:
        from urllib.parse import urlencode
        payload=urlencode(body).encode()
    else:payload=None if body is None else json.dumps(body,allow_nan=False,ensure_ascii=False).encode()
    if payload is not None and len(payload)>65536: raise ValueError("Request body exceeds 64 KiB")
    dest=urlsplit(op["origin"])
    port=dest.port or (443 if dest.scheme=="https" else 80)
    connection=None
    started=time.monotonic()
    try:
        # Resolve once and pin the socket to a validated IPv4 address. HTTPS still
        # uses the configured DNS name for SNI and certificate verification.
        ips=list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(dest.hostname,port,socket.AF_INET,socket.SOCK_STREAM)))
        if not ips or not all(safe_address(ip) for ip in ips): raise ValueError("API destination resolves to a prohibited address")
        if dest.scheme=="https":
            connection=http.client.HTTPSConnection(dest.hostname,port,timeout=timeout,context=ssl.create_default_context())
        else:
            connection=http.client.HTTPConnection(dest.hostname,port,timeout=timeout)
        connection._create_connection=lambda address,timeout=None,source_address=None: socket.create_connection((ips[0],port),timeout,source_address)
        headers={"Accept":"application/json","Accept-Encoding":"identity","Connection":"close"}
        if payload is not None: headers["Content-Type"]="application/x-www-form-urlencoded" if form else "application/json"
        if op["token_alias"]:
            token=tokens[op["token_alias"]]
            headers["Authorization"]="Bearer "+(token["token"] if isinstance(token,dict) else token)
        if internal_headers: headers.update(internal_headers)
        if xml: headers["Accept"]="application/xml,text/xml"
        connection.request(method,request_path,body=payload,headers=headers)
        response=connection.getresponse()
        if response_observer is not None:response_observer(response)
        # Never follow redirects or expose upstream headers.
        chunks=[]; size=0
        while True:
            if time.monotonic()-started>deadline: raise TimeoutError()
            chunk=response.read1(min(16384,max_response+1-size))
            if not chunk: break
            chunks.append(chunk);size+=len(chunk)
            if size>max_response: raise ValueError("API response exceeds configured size limit")
        data=b"".join(chunks)
        if xml:
            try: result=data.decode("utf-8-sig")
            except UnicodeError: raise ValueError("Metadata is not UTF-8") from None
        elif not data: result=None
        else:
            try: result=json.loads(data,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Invalid JSON")))
            except (ValueError,UnicodeError,RecursionError): raise ValueError("API response is not valid JSON")
            # Reject nonfinite numbers created by huge exponents as well.
            try: json.dumps(result,allow_nan=False)
            except (ValueError,RecursionError): raise ValueError("Invalid JSON response")
        return {"status":response.status,"ok":200<=response.status<300,"elapsed_ms":round((time.monotonic()-started)*1000),"data":result}
    except (OSError,http.client.HTTPException):
        raise ValueError("API connection failed or timed out") from None
    finally:
        if connection: connection.close()
