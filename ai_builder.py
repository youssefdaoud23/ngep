"""Constrained AI generation: model output is untrusted data, never executable."""
import json, os, re, secrets, threading
import api_designer

ALLOWED={"text","textarea","number","checkbox","email","date","select","radio","switch","time","url","heading","paragraph","divider","section","columns","callout","badge","metric","spacer"}
SLOT=threading.BoundedSemaphore(1)
SYSTEM="""You design business forms for NGEP Studio. Return one JSON object, no markdown.
Structure: {"name":"App name","pages":[{"label":"Page name","children":[{"type":"section","label":"Details","children":[{"type":"text","label":"Name","required":true}]}]}]}.
Allowed types: text, textarea, number, checkbox, email, date, select, radio, switch, time, url, heading, paragraph, divider, section, columns, callout, badge, metric, spacer.
Every component needs a nonempty label. Inputs can have required (boolean), help and placeholder (strings). Select and radio need options (array of distinct nonempty strings). Paragraph and callout use content (string); callout and badge may have tone (info, success, warning, danger, neutral). Metric has value and content strings. Spacer has size (small, medium, large). Section and columns need children (array of components). Do not add children to other types.
Keep to 1–10 pages, at most 60 components and at most 4 nested levels. Include at least one input. No IDs, API URLs, existing table IDs, workflow triggers, scripts, credentials, HTML, executable code or external actions. The server assigns IDs and the user decides whether to create a database table. Use the requested language for labels. Only design the form, do not claim that approval processes or external systems are implemented."""

KINDS={"ollama","openai","openai-responses","anthropic","gemini","compatible","cloud"}
DEFAULTS={"openai":"https://api.openai.com","openai-responses":"https://api.openai.com","anthropic":"https://api.anthropic.com","gemini":"https://generativelanguage.googleapis.com"}
def validate_provider(key,p):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",key) or not isinstance(p,dict): raise ValueError("Invalid AI provider alias")
    kind=p.get("kind")
    if not isinstance(kind,str) or kind not in KINDS: raise ValueError("Unsupported AI provider type")
    dest=api_designer.origin(p.get("origin") or DEFAULTS.get(kind,""))
    if kind in DEFAULTS and dest!=DEFAULTS[kind]: raise ValueError("Use compatible for custom OpenAI endpoints; native providers require their official origin")
    model=p.get("model");token=p.get("token","");label=p.get("label",key)
    if not isinstance(model,str) or not model.strip() or len(model)>200 or any(ord(ch)<32 for ch in model): raise ValueError("Invalid AI model")
    if not isinstance(label,str) or not label.strip() or len(label)>100: raise ValueError("Invalid AI provider label")
    if not isinstance(token,str) or len(token)>4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token): raise ValueError("Invalid AI token")
    if kind not in ("ollama","compatible") and not token: raise ValueError("Cloud AI requires an API token")
    if (kind!="ollama" and kind!="compatible" or token) and not dest.startswith("https://"): raise ValueError("Cloud AI and credentials require HTTPS")
    path=p.get("path","/v1/chat/completions")
    if kind=="compatible":
        if not isinstance(path,str) or not re.fullmatch(r"/(?:[a-zA-Z0-9_-]+/)*chat/completions",path): raise ValueError("Compatible path must end in /chat/completions")
    else: path="/v1/chat/completions"
    limit=p.get("token_limit",4096)
    if type(limit) is not int or not 512<=limit<=16384: raise ValueError("AI token limit must be 512–16384")
    param=p.get("token_parameter","max_completion_tokens" if kind in ("openai","cloud") else "max_tokens")
    if param not in ("max_tokens","max_completion_tokens"): raise ValueError("Invalid AI token parameter")
    return {"kind":kind,"origin":dest,"model":model.strip(),"token":token,"label":label.strip(),"path":path,"token_limit":limit,"token_parameter":param,"json_mode":p.get("json_mode",True) is True}

def config():
    raw=json.loads(os.getenv("NGEP_AI_PROVIDERS_JSON","{}") or "{}")
    if not isinstance(raw,dict) or len(raw)>20: raise ValueError("Invalid AI provider catalog")
    out={key:validate_provider(key,p) for key,p in raw.items()}
    for name,kind in (("OLLAMA","ollama"),("CLOUD","cloud")):
        prefix="NGEP_AI_"+name+"_"
        origin=os.getenv(prefix+"ORIGIN","").strip()
        model=os.getenv(prefix+"MODEL","").strip()
        token=os.getenv(prefix+"TOKEN","")
        if not origin and not model and not token: continue
        if kind in out: raise ValueError("AI provider alias is already configured")
        out[kind]=validate_provider(kind,{"kind":kind,"origin":origin,"model":model,"token":token,"label":"Ollama" if kind=="ollama" else "Cloud AI"})
    return out

def public_config(providers):
    return [{"id":key,"label":p["label"],"model":p["model"],"external":p["kind"]!="ollama","kind":p["kind"]} for key,p in providers.items()]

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
        if kind in {"text","textarea","number","checkbox","email","date","select","radio","switch","time","url"}:
            allowed|={"required","help"}
            if kind in {"text","textarea","number","email","url"}: allowed.add("placeholder")
            if kind in ("select","radio"): allowed.add("options")
        if kind in ("paragraph","callout","metric"): allowed.add("content")
        if kind in ("callout","badge"):allowed.add("tone")
        if kind=="metric":allowed.add("value")
        if kind=="spacer":allowed.add("size")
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
        kind=provider["kind"];limit=provider.get("token_limit",4096);headers=None;token=provider["token"]
        if kind=="ollama":
            path="/api/chat";data.update(format="json",think=False,options={"num_predict":limit,"num_ctx":8192})
        elif kind=="anthropic":
            path="/v1/messages";data={"model":provider["model"],"system":SYSTEM,"messages":[messages[1]],"max_tokens":limit}
            headers={"anthropic-version":"2023-06-01","x-api-key":token};token=""
        elif kind=="openai-responses":
            path="/v1/responses";data={"model":provider["model"],"instructions":SYSTEM,"input":prompt.strip(),"text":{"format":{"type":"json_object"}},"max_output_tokens":limit,"store":False}
        else:
            path="/v1beta/openai/chat/completions" if kind=="gemini" else provider.get("path","/v1/chat/completions")
            data[provider.get("token_parameter","max_completion_tokens")]=limit
            if provider.get("json_mode",True):data["response_format"]={"type":"json_object"}
        op={"name":"AI generation","origin":provider["origin"],"method":"POST","path":path,"token_alias":"ai" if token else ""}
        result=api_designer.execute(op,data,(provider["origin"],),{"ai":token} if token else {},timeout=180,deadline=240,internal_headers=headers)
        if not result["ok"]: raise ValueError("AI provider returned HTTP "+str(result["status"]))
        try:
            body=result["data"]
            if provider["kind"]=="ollama":
                if body.get("done_reason")=="length": raise ValueError("Model output was truncated")
                content=body["message"]["content"]
            elif kind=="anthropic":
                if body.get("stop_reason") not in ("end_turn","stop_sequence"): raise ValueError("Incomplete Claude response")
                content="".join(x["text"] for x in body["content"] if x.get("type")=="text")
            elif kind=="openai-responses":
                if body.get("status")!="completed": raise ValueError("Incomplete Responses output")
                content="".join(x["text"] for item in body["output"] if item.get("type")=="message" for x in item["content"] if x.get("type")=="output_text")
            else:
                choice=body["choices"][0]
                if choice.get("finish_reason") not in (None,"stop"): raise ValueError("Model did not complete a JSON proposal")
                content=choice["message"]["content"]
            if not isinstance(content,str) or len(content)>100000: raise ValueError("Invalid AI output")
            content=content.strip()
            if content.startswith("```") and content.endswith("```"):
                content=re.sub(r"^```(?:json)?\s*|\s*```$","",content,flags=re.IGNORECASE)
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
        kind={"number":"number","checkbox":"boolean","switch":"boolean","date":"date","email":"email"}.get(f["type"],"text")
        columns.append({"key":key,"label":f["label"][:100],"type":kind,"required":f["required"]})
        mapping[f["id"]]=key
    if not 1<=len(columns)<=30: raise ValueError("Automatic database creation requires 1–30 inputs")
    return columns,mapping
