"""Optional single-issuer OpenID Connect authorization-code flow with PKCE."""
import base64,hashlib,hmac,json,os,re,secrets,threading,time
from urllib.parse import urlsplit,urlencode
import jwt
import api_designer

COOKIE="__Host-ngep-oidc"
PENDING={}
LOCK=threading.Lock()
def https_url(value):
    if not isinstance(value,str) or len(value)>2048 or any(ord(c)<33 or ord(c)>126 for c in value):raise ValueError("Invalid OIDC HTTPS URL")
    p=urlsplit(value)
    if p.scheme!="https" or p.query or p.fragment or p.username is not None or p.password is not None:raise ValueError("OIDC URLs must be HTTPS without query, fragment or credentials")
    origin=api_designer.origin("https://"+p.netloc)
    if not p.path.startswith("/") and p.path:raise ValueError("Invalid OIDC URL path")
    if p.path.startswith("//") or "\\" in p.path:raise ValueError("Invalid OIDC URL path")
    return origin,p.path or "/"
def config(tls_enabled):
    raw=os.getenv("NGEP_OIDC_JSON","").strip()
    if not raw:return None
    if not tls_enabled:raise ValueError("OIDC requires direct HTTPS")
    p=json.loads(raw)
    if not isinstance(p,dict):raise ValueError("Invalid OIDC settings")
    for key in ("issuer","authorization_url","token_url","jwks_url","redirect_uri"):https_url(p.get(key))
    if urlsplit(p["redirect_uri"]).path!="/api/oidc/callback":raise ValueError("OIDC redirect URI must end in /api/oidc/callback")
    client=p.get("client_id");secret=p.get("client_secret");label=p.get("label","Enterprise SSO")
    for value in (client,secret,label):
        if not isinstance(value,str) or not value.strip() or len(value)>4096 or any(ord(ch)<32 for ch in value):raise ValueError("Invalid OIDC client configuration")
    method=p.get("token_auth_method","client_secret_post")
    if method not in ("client_secret_basic","client_secret_post"):raise ValueError("Unsupported OIDC token authentication")
    return {**p,"label":label[:100],"token_auth_method":method}

def initialize(c):
    c.execute("""CREATE TABLE IF NOT EXISTS oidc_links(issuer TEXT NOT NULL,client_id TEXT NOT NULL,subject TEXT NOT NULL,user_id TEXT NOT NULL REFERENCES users(id),PRIMARY KEY(issuer,client_id,subject),UNIQUE(issuer,client_id,user_id))""")

def start(p):
    now=time.monotonic();state=secrets.token_urlsafe(32);browser=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with LOCK:
        for k,v in list(PENDING.items()):
            if v["expires"]<=now:PENDING.pop(k,None)
        if len(PENDING)>=100:raise ValueError("Too many pending SSO requests; try later")
        PENDING[state]={"browser":browser,"nonce":nonce,"verifier":verifier,"expires":now+300}
    q={"response_type":"code","client_id":p["client_id"],"redirect_uri":p["redirect_uri"],"scope":"openid","state":state,"nonce":nonce,"code_challenge":challenge,"code_challenge_method":"S256","response_mode":"query"}
    return p["authorization_url"]+"?"+urlencode(q),browser

def consume(state,browser):
    if not isinstance(state,str) or not isinstance(browser,str) or len(state)>100 or len(browser)>100:raise ValueError("Invalid SSO state")
    with LOCK:
        record=PENDING.get(state)
        if not record or record["expires"]<=time.monotonic() or not hmac.compare_digest(record["browser"],browser):raise ValueError("Invalid or expired SSO state")
        PENDING.pop(state)
    return record

def state_cookie(value,age=300):return COOKIE+"="+value+"; Path=/; HttpOnly; SameSite=Lax; Secure; Max-Age="+str(age)
def read_cookie(raw):
    from http.cookies import SimpleCookie,CookieError
    try:
        c=SimpleCookie(raw);return c[COOKIE].value if COOKIE in c else ""
    except CookieError:return ""

def request_json(url,body=None,headers=None):
    origin,path=https_url(url)
    op={"name":"OIDC","origin":origin,"path":path,"method":"POST" if body is not None else "GET","token_alias":""}
    result=api_designer.execute(op,body,(origin,),{},timeout=10,deadline=20,internal_headers=headers,form=body is not None)
    if not result["ok"] or not isinstance(result["data"],dict):raise ValueError("Identity provider request failed")
    return result["data"]

def validate_id_token(p,token,jwks,nonce):
    try:
        if not isinstance(token,str) or len(token)>32768 or not isinstance(jwks,dict):raise ValueError()
        header=jwt.get_unverified_header(token)
        kid=header.get("kid")
        if header.get("alg")!="RS256" or not isinstance(kid,str) or not 1<=len(kid)<=256:raise ValueError()
        keys=jwks.get("keys")
        if not isinstance(keys,list) or len(keys)>100:raise ValueError()
        matches=[k for k in keys if isinstance(k,dict) and k.get("kid")==kid and k.get("kty")=="RSA" and k.get("use","sig")=="sig" and k.get("alg","RS256")=="RS256"]
        if len(matches)!=1:raise ValueError()
        key=jwt.PyJWK.from_dict(matches[0],algorithm="RS256").key
        if key.key_size<2048:raise ValueError()
        claims=jwt.decode(token,key,algorithms=["RS256"],issuer=p["issuer"],audience=p["client_id"],options={"require":["iss","sub","aud","exp","iat","nonce"]},leeway=30)
        aud=claims["aud"] if isinstance(claims["aud"],list) else [claims["aud"]]
        if aud!=[p["client_id"]] or claims.get("azp",p["client_id"])!=p["client_id"]:raise ValueError()
        if not isinstance(claims["nonce"],str) or not hmac.compare_digest(claims["nonce"],nonce):raise ValueError()
        if not isinstance(claims["sub"],str) or not 1<=len(claims["sub"])<=255 or any(ord(ch)<33 or ord(ch)>126 for ch in claims["sub"]):raise ValueError()
        if type(claims["iat"]) is not int or type(claims["exp"]) is not int or claims["iat"]<time.time()-600:raise ValueError()
        return claims["sub"]
    except (jwt.PyJWTError,ValueError,TypeError,KeyError,AttributeError,OverflowError):raise ValueError("Invalid identity token") from None

def exchange(p,code,record):
    if not isinstance(code,str) or not 1<=len(code)<=4096:raise ValueError("Invalid authorization code")
    body={"grant_type":"authorization_code","code":code,"redirect_uri":p["redirect_uri"],"code_verifier":record["verifier"],"client_id":p["client_id"]}
    headers={}
    if p["token_auth_method"]=="client_secret_basic":
        from urllib.parse import quote_plus
        auth=quote_plus(p["client_id"])+":"+quote_plus(p["client_secret"])
        headers["Authorization"]="Basic "+base64.b64encode(auth.encode()).decode()
    else:body["client_secret"]=p["client_secret"]
    data=request_json(p["token_url"],body,headers)
    jwks=request_json(p["jwks_url"])
    return validate_id_token(p,data.get("id_token"),jwks,record["nonce"])

def linked_user(c,p,subject):
    from identity import principal
    row=c.execute("SELECT u.* FROM users u JOIN oidc_links l ON l.user_id=u.id WHERE l.issuer=? AND l.client_id=? AND l.subject=? AND u.enabled=1",(p["issuer"],p["client_id"],subject)).fetchone()
    return principal(row) if row else None
def subject_for(c,p,ident):
    row=c.execute("SELECT subject FROM oidc_links WHERE issuer=? AND client_id=? AND user_id=?",(p["issuer"],p["client_id"],ident)).fetchone()
    return row[0] if row else ""
def link(c,p,ident,subject):
    if not isinstance(subject,str) or len(subject)>255 or any(ord(ch)<33 or ord(ch)>126 for ch in subject):raise ValueError("Invalid OIDC subject")
    if not c.execute("SELECT 1 FROM users WHERE id=?",(ident,)).fetchone():raise ValueError("Managed user required")
    if subject and c.execute("SELECT 1 FROM oidc_links WHERE issuer=? AND client_id=? AND subject=? AND user_id<>?",(p["issuer"],p["client_id"],subject,ident)).fetchone():raise ValueError("OIDC subject already linked")
    c.execute("DELETE FROM oidc_links WHERE issuer=? AND client_id=? AND user_id=?",(p["issuer"],p["client_id"],ident))
    if subject:c.execute("INSERT INTO oidc_links VALUES(?,?,?,?)",(p["issuer"],p["client_id"],subject,ident))
