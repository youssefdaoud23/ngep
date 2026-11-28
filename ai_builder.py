"""Constrained AI generation: model output is untrusted data, never executable."""
import json, os, re, secrets, threading
import api_designer

ALLOWED={"text","textarea","number","checkbox","email","date","select","heading","paragraph","divider","section","columns"}
SLOT=threading.BoundedSemaphore(1)
SYSTEM="""You design business forms for NGEP Studio. Return one JSON object, no markdown.
Structure: {"name":"App name","pages":[{"label":"Page name","children":[{"type":"section","label":"Details","children":[{"type":"text","label":"Name","required":true}]}]}]}.
Allowed types: text, textarea, number, checkbox, email, date, select, heading, paragraph, divider, section, columns.
Every component needs a nonempty label. Inputs can have required (boolean), help and placeholder (strings). Select needs options (array of distinct nonempty strings). Paragraph uses content (string). Section and columns need children (array of components). Do not add children to other types.
Keep to 1–10 pages, at most 60 components and at most 4 nested levels. Include at least one input. No IDs, API URLs, existing table IDs, workflow triggers, scripts, credentials, HTML, executable code or external actions. The server assigns IDs and the user decides whether to create a database table. Use the requested language for labels. Only design the form, do not claim that approval processes or external systems are implemented."""

def config():
    out={}
    for name,kind in (("OLLAMA","ollama"),("CLOUD","cloud")):
        prefix="NGEP_AI_"+name+"_"
        raw=os.getenv(prefix+"ORIGIN","").strip()
        model=os.getenv(prefix+"MODEL","").strip()
        token=os.getenv(prefix+"TOKEN","")
        if not raw and not model and not token: continue
        dest=api_designer.origin(raw)
        if not model or len(model)>200 or any(ord(ch)<32 for ch in model): raise ValueError("Invalid AI model")
        if kind=="cloud" and (not dest.startswith("https://") or not token): raise ValueError("Cloud AI requires HTTPS and a bearer token")
        if token and (not dest.startswith("https://") or len(token)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token)): raise ValueError("Invalid AI token")
        out[kind]={"kind":kind,"origin":dest,"model":model,"token":token}
    return out

def public_config(providers):
    return [{"id":key,"label":"Ollama (configured server)" if key=="ollama" else "Cloud AI (external service)","model":p["model"],"external":key=="cloud"} for key,p in providers.items()]

def normalize(raw,validate_schema):
    if not isinstance(raw,dict) or set(raw)-{"name","pages"}: raise ValueError("AI proposal contains unsupported application properties")
    pages=raw.get("pages")
    if not isinstance(pages,list) or not 1<=len(pages)<=10: raise ValueError("AI proposal requires 1–10 pages")
    count=0
    def node(f,depth):
        nonlocal count
        count+=1
        if count>60 or depth>4 or not isinstance(f,dict): raise ValueError("AI proposal exceeds component limits")
        kind=f.get("type")
        if not isinstance(kind,str) or kind not in ALLOWED: raise ValueError("AI proposal uses unsupported component type")
        allowed={"type","label"}
        if kind in {"text","textarea","number","checkbox","email","date","select"}:
            allowed|={"required","help"}
            if kind in {"text","textarea","number","email"}: allowed.add("placeholder")
            if kind=="select": allowed.add("options")
        if kind=="paragraph": allowed.add("content")
        if kind in {"section","columns"}: allowed.add("children")
        if set(f)-allowed: raise ValueError("AI proposal contains unsupported component properties")
        if "required" in f and type(f["required"]) is not bool: raise ValueError("Invalid required flag")
        result={**f,"id":secrets.token_hex(12)}
        if kind in {"section","columns"}:
            children=f.get("children")
            if not isinstance(children,list) or len(children)>60: raise ValueError("Invalid AI container")
            result["children"]=[node(x,depth+1) for x in children]
        return result
    clean=[]
    for p in pages:
        if not isinstance(p,dict) or set(p)!={"label","children"} or not isinstance(p["children"],list) or len(p["children"])>60: raise ValueError("Invalid AI page")
        clean.append({"id":secrets.token_hex(12),"label":p["label"],"children":[node(f,1) for f in p["children"]]})
    return validate_schema({"name":raw.get("name"),"schema_version":2,"workflow":False,"pages":clean})

def generate(provider,prompt,validate_schema):
    if not isinstance(prompt,str) or not 10<=len(prompt.strip())<=4000: raise ValueError("Describe the app in 10–4000 characters")
    if not SLOT.acquire(blocking=False): raise ValueError("Another AI generation is running")
    try:
        messages=[{"role":"system","content":SYSTEM},{"role":"user","content":prompt.strip()}]
        data={"model":provider["model"],"messages":messages,"stream":False}
        if provider["kind"]=="ollama":
            path="/api/chat";data.update(format="json",think=False,options={"num_predict":4096,"num_ctx":8192})
        else:
            path="/v1/chat/completions";data.update(response_format={"type":"json_object"},max_completion_tokens=4096)
        op={"name":"AI generation","origin":provider["origin"],"method":"POST","path":path,"token_alias":"ai" if provider["token"] else ""}
        result=api_designer.execute(op,data,(provider["origin"],),{"ai":provider["token"]} if provider["token"] else {},timeout=180,deadline=240)
        if not result["ok"]: raise ValueError("AI provider returned HTTP "+str(result["status"]))
        try:
            body=result["data"]
            if provider["kind"]=="ollama":
                if body.get("done_reason")=="length": raise ValueError("Model output was truncated")
                content=body["message"]["content"]
            else:
                choice=body["choices"][0]
                if choice.get("finish_reason") not in (None,"stop"): raise ValueError("Model did not complete a JSON proposal")
                content=choice["message"]["content"]
            if not isinstance(content,str) or len(content)>100000: raise ValueError("Invalid AI output")
            raw=json.loads(content)
        except (KeyError,IndexError,TypeError,AttributeError,ValueError,RecursionError):
            raise ValueError("AI did not return a complete JSON application proposal") from None
        return normalize(raw,validate_schema)
    finally:
        SLOT.release()

def table_plan(schema,fields):
    """Deterministic mapping; no model-supplied table names or SQL identifiers."""
    columns=[];mapping={}
    for f in fields:
        key=re.sub(r"[^a-z0-9_]+","_",f["label"].lower()).strip("_")
        if not key or not key[0].isalpha():key="field_"+key
        key=key[:32];base=key;i=2
        while key in mapping.values():key=base+"_"+str(i);i+=1
        kind={"number":"number","checkbox":"boolean","date":"date","email":"email"}.get(f["type"],"text")
        columns.append({"key":key,"label":f["label"][:100],"type":kind,"required":f["required"]})
        mapping[f["id"]]=key
    if not 1<=len(columns)<=30: raise ValueError("Automatic database creation requires 1–30 inputs")
    return columns,mapping
