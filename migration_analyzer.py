"""Static analysis of a deliberately limited, documented UI5 XML view subset.

Never executes source, resolves URLs, loads controllers or interprets bindings.
Only blocker-free candidates may become native NGEP drafts; that is not parity.
"""
import hashlib,json,re
import xml.etree.ElementTree as ET
from xml.parsers import expat

MAX_BYTES=48000
MAX_ELEMENTS=160
MAX_DEPTH=12
M="sap.m"
MVC="sap.ui.core.mvc"
ID=re.compile(r"[A-Za-z0-9_-]{1,64}")
CONTROL_TYPES={"Input":"text","TextArea":"textarea","CheckBox":"checkbox","DatePicker":"date","Text":"paragraph","Title":"heading","Label":"paragraph","VBox":"section"}
INPUT_TYPES={"Input","TextArea","CheckBox","DatePicker"}
EVENTS={"press","change","liveChange","select","selectionChange","submit","search","valueHelpRequest","afterRendering","beforeRendering","onInit","tap","itemPress"}

def split(tag):
    if tag.startswith("{"):return tuple(tag[1:].split("}",1))
    return "",tag

def review_digest(report):
    """Bind confirmation to the exact server-derived review, not just source bytes."""
    if report["candidate"] is None:
        return None
    payload = {key: report[key] for key in ("format", "source_sha256", "candidate", "controls", "issues", "ui5_preview")}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(("ngep-migration-review-v1\n" + canonical).encode("ascii")).hexdigest()


def preview_limits(model):
    """Match the sandbox renderer's UTF-16 length, nesting and count limits."""
    def length(value):
        return len(value.encode("utf-16-le")) // 2
    count=0
    def walk(node,depth):
        nonlocal count
        count+=1
        if depth>4 or count>160:raise ValueError("Preview exceeds control/depth limits")
        for key,value in node["props"].items():
            if isinstance(value,str) and length(value)>(2000 if key=="text" else 160):
                raise ValueError("Preview literal exceeds UTF-16 length limit")
        for child in node["children"]:walk(child,depth+1)
    if not 1<=len(model["pages"])<=20:raise ValueError("Preview page limit")
    for page in model["pages"]:
        if length(page["title"])>100:raise ValueError("Preview page title exceeds UTF-16 length limit")
        for node in page["nodes"]:walk(node,1)


def bounded_xml(source):
    # Use Expat's explicit DTD rejection and bounded callbacks, not an
    # executable view loader. Build only an inert standard library tree.
    parser=expat.ParserCreate(namespace_separator="}")
    builder=ET.TreeBuilder();depth=0;count=0
    def tag(raw):return "{"+raw if "}" in raw else raw
    def start(name,attrs):
        nonlocal depth,count
        depth+=1;count+=1
        if depth>MAX_DEPTH or count>MAX_ELEMENTS or len(attrs)>30:raise ValueError("XML view exceeds structural limits")
        builder.start(tag(name),{tag(k):v for k,v in attrs.items()})
    def end(name):
        nonlocal depth
        builder.end(tag(name));depth-=1
    def reject(*args):raise ValueError("DTD, entities and processing instructions are not supported")
    parser.StartElementHandler=start;parser.EndElementHandler=end;parser.CharacterDataHandler=builder.data
    parser.StartDoctypeDeclHandler=reject;parser.EntityDeclHandler=reject;parser.ExternalEntityRefHandler=reject;parser.ProcessingInstructionHandler=reject
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:parser.Parse(source,True)
    except expat.ExpatError:raise ValueError("Invalid or unsupported UI5 XML view") from None
    return builder.close()

def analyze(source,name,validate_schema):
    if not isinstance(source,str) or not source.strip() or len(source.encode("utf-8"))>MAX_BYTES:raise ValueError("Upload a nonempty UTF-8 source file of at most 48,000 bytes")
    if not isinstance(name,str) or not name.strip() or len(name)>100:raise ValueError("Enter an application name of 1–100 characters")
    digest=hashlib.sha256(source.encode("utf-8")).hexdigest()
    out={"format":"ui5-xml-view","source_sha256":digest,"controls":[],"issues":[],"candidate":None,"ui5_preview":None,"certified":False}
    issues=out["issues"];inventory=out["controls"]
    def issue(severity,path,code,message):issues.append({"severity":severity,"path":path,"code":code,"message":message})
    if not source.lstrip().startswith("<"):
        out["format"]="unsupported"
        issue("blocker","/","unknown_format","Only standalone UI5 XML views are supported. Neptune package JSON, archives, generated JS and other exports require a separately verified format adapter.")
        return out
    try:root=bounded_xml(source)
    except ValueError as e:
        issue("blocker","/","invalid_xml",str(e));return out
    if split(root.tag)!=(MVC,"View"):
        out["format"]="unsupported"
        issue("blocker","/","unknown_root","Expected a sap.ui.core.mvc.View XML document.")
        return out
    used=set();source_ids={};paths={};parents={ch:parent for parent in root.iter() for ch in parent}
    def scan(node,path):
        paths[id(node)]=path
        raw=node.get("id")
        if raw:
            if raw in source_ids:issue("blocker",path,"duplicate_id","Duplicate source control ID")
            else:source_ids[raw]=node
        for i,ch in enumerate(node):scan(ch,path+"/"+split(ch.tag)[1]+"["+str(i+1)+"]")
    scan(root,"/View")
    def ident(node):
        raw=node.get("id")
        if raw and ID.fullmatch(raw) and raw not in used:result=raw
        else:
            result="ui5_"+hashlib.sha256(paths[id(node)].encode()).hexdigest()[:24]
            while result in used or result in source_ids:result+="x"
            if raw:issue("warning",paths[id(node)],"id_remap","Source ID is not a valid unique NGEP ID; deterministic remapping applied")
        used.add(result);return result
    def check(node,allowed):
        path=paths[id(node)]
        if (node.text or "").strip() or any((child.tail or "").strip() for child in node):issue("blocker",path,"inline_text","Inline text or mixed XML content is not supported")
        for key,value in node.attrib.items():
            if "{" in value or "}" in value:
                issue("blocker",path,"binding","Model/expression binding requires a compatibility adapter ("+key+")")
            elif key in EVENTS or key.startswith("on") or key=="controllerName":
                issue("blocker",path,"event_or_controller","Controller or event behavior requires review ("+key+")")
            elif key not in allowed:
                issue("blocker",path,"unsupported_property","Unsupported property or aggregation setting ("+key+")")
    def literal(node,key,default=""):
        value=node.get(key,default)
        return default if "{" in value or "}" in value else value
    def label(node,default):
        result=literal(node,"text",default).strip()
        return result or default
    def boolean(node,key):
        value=literal(node,key,"false")
        if value not in ("true","false"):issue("blocker",paths[id(node)],"invalid_boolean","Expected literal true/false for "+key)
        return value=="true"
    # A labelFor association can become an NGEP input label only when the
    # target is known and in the same XML container. Preserve the mapping in
    # the report; the standalone label is intentionally merged, not dropped.
    labels={}
    for parent in root.iter():
        siblings=list(parent)
        for node in siblings:
            if split(node.tag)!=(M,"Label") or not node.get("labelFor"):continue
            target=source_ids.get(node.get("labelFor"))
            path=paths[id(node)]
            if target is None or target not in siblings or split(target.tag)[0]!=M or split(target.tag)[1] not in INPUT_TYPES or id(target) in labels:
                issue("blocker",path,"label_association","labelFor must target one supported input in the same container")
            else:labels[id(target)]=node
    merged={id(n):target for target,n in labels.items()}
    mapped={}
    def entry(node,kind,target_id):
        item={"path":paths[id(node)],"source_type":".".join(split(node.tag)),"source_id":node.get("id",""),"target_type":kind,"target_id":target_id}
        inventory.append(item);return item
    def control(node):
        ns,kind=split(node.tag);path=paths[id(node)]
        if ns==M and kind in ("content","items"):
            parent=parents.get(node)
            if parent is None or (kind=="items" and split(parent.tag)!=(M,"VBox")) or (kind=="content" and split(parent.tag) not in ((M,"Page"),(MVC,"View"))):
                issue("blocker",path,"invalid_aggregation","Aggregation does not belong to its parent control")
            check(node,set())
            return [x for child in node for x in control(child)]
        if ns!=M or kind not in CONTROL_TYPES:
            issue("blocker",path,"unsupported_control","Unsupported control or aggregation: "+ns+"."+kind)
            entry(node,"unsupported","")
            check(node,{"id"})
            for child in node:control(child)
            return []
        if id(node) in merged:
            check(node,{"id","text","labelFor","required"})
            # Resolved after conversion, even if label follows its target.
            entry(node,"merged_input_label","")
            return []
        target_id=ident(node);mapped[id(node)]=target_id;typ=CONTROL_TYPES[kind];n={"id":target_id,"type":typ,"label":kind}
        entry(node,typ,target_id)
        if kind in INPUT_TYPES:
            allowed={"id","required"}
            if kind in ("Input","TextArea"):allowed|={"placeholder","value"}
            if kind=="Input":allowed.add("type")
            if kind=="CheckBox":allowed|={"text","selected"}
            if kind=="DatePicker":allowed.add("value")
            check(node,allowed)
            associate=labels.get(id(node))
            default=label(node,node.get("id") or kind) if kind=="CheckBox" else node.get("id") or kind
            n["label"]=label(associate,default) if associate is not None else default
            if kind=="CheckBox" and associate is not None and literal(node,"text").strip() and literal(node,"text").strip()!=n["label"]:
                issue("blocker",path,"checkbox_label_loss","Separate checkbox text and associated label cannot both be preserved in one native field")
            if associate is None and kind!="CheckBox":issue("warning",path,"label_added","NGEP adds a generated field label; verify visual appearance")
            n["required"]=boolean(node,"required") or (associate is not None and boolean(associate,"required"))
            if kind=="Input":
                input_kind=literal(node,"type","Text")
                if input_kind not in ("Text","Number","Email","Url"):issue("blocker",path,"input_type","Unsupported UI5 input type")
                else:n["type"]={"Text":"text","Number":"number","Email":"email","Url":"url"}[input_kind]
            if kind in ("Input","TextArea"):n["placeholder"]=literal(node,"placeholder")
            if literal(node,"value") or kind=="CheckBox" and boolean(node,"selected"):
                issue("blocker",path,"initial_value","Initial value requires manual conversion")
        elif kind=="VBox":
            check(node,{"id"})
            n["label"]="Group"
            n["children"]=[x for child in node for x in control(child)]
            issue("warning",path,"layout_approximation","VBox maps to a titled NGEP section, not pixel-identical UI5 layout")
        else:
            check(node,{"id","text"} if kind!="Label" else {"id","text","labelFor","required"})
            if kind=="Label" and node.get("labelFor"):issue("blocker",path,"label_association","Unresolved label association")
            text=label(node,kind)
            if kind=="Title":n["label"]=text
            else:n["label"]=kind;n["content"]=literal(node,"text")
        if kind!="VBox" and len(node):
            issue("blocker",path,"nested_control","This control has unsupported child content")
            for child in node:control(child)
        for row in inventory:
            if row["path"]==path:row["target_type"]=n["type"]
        return [n]
    check(root,{"id"})
    pages=[];preview_pages=[]
    def page(node):
        check(node,{"id","title","showNavButton"})
        if boolean(node,"showNavButton"):issue("blocker",paths[id(node)],"navigation","UI5 navigation requires a compatibility adapter")
        pid=ident(node);entry(node,"page",pid);preview_pages.append((node,list(node),literal(node,"title","Page")))
        return {"id":pid,"label":literal(node,"title","Page").strip() or "Page","children":[x for ch in node for x in control(ch)]}
    children=list(root)
    if len(children)==1 and split(children[0].tag)==(M,"App"):
        container=children[0];check(container,{"id"});entry(container,"page_container","")
        children=list(container)
        if len(children)==1 and split(children[0].tag)==(M,"pages"):
            check(children[0],set());children=list(children[0])
        if not children or any(split(ch.tag)!=(M,"Page") for ch in children):
            issue("blocker",paths[id(container)],"unsupported_app_structure","App must contain only sap.m.Page elements")
            for ch in children:control(ch)
        else:pages=[page(ch) for ch in children]
    elif children and all(split(ch.tag)==(M,"Page") for ch in children):pages=[page(ch) for ch in children]
    else:
        pages=[{"id":ident(root),"label":name.strip(),"children":[x for ch in children for x in control(ch)]}]
        preview_pages.append((root,children,name.strip()))
    for row in inventory:
        if row["target_type"]=="merged_input_label":
            target=next((target for label_id,target in merged.items() if paths[label_id]==row["path"]),None)
            row["target_id"]=mapped.get(target,"")
            issue("warning",row["path"],"label_merged","Label and input merged into a native labeled field")
    if len(pages)>1:issue("warning","/View","navigation_approximation","NGEP page navigation is not the same as UI5 App navigation")
    issue("warning","/View","not_certified","Native rendering and submission semantics differ; review the draft and compare with the original application")
    if not any(i["severity"]=="blocker" for i in issues):
        try:
            out["candidate"]=validate_schema({"name":name.strip(),"schema_version":2,"workflow":False,"pages":pages})
            out["ui5_preview"]=preview_model(preview_pages,paths,source_ids)
            preview_limits(out["ui5_preview"])
        except ValueError as e:
            out["candidate"]=None;out["ui5_preview"]=None;issue("blocker","/View","schema_validation",str(e))
    return out


def preview_model(pages,paths,source_ids):
    """Use only literal, independently validated control properties; never XML/JS."""
    def ident(node):return "legacy-"+hashlib.sha256(paths[id(node)].encode()).hexdigest()[:24]
    def controls(node):
        ns,kind=split(node.tag)
        if ns!=M:raise ValueError("Unsupported preview namespace")
        if kind in ("content","items"):return [x for child in node for x in controls(child)]
        if kind not in CONTROL_TYPES:raise ValueError("Unsupported preview control")
        props={}
        for key in ("text","placeholder","type"):
            if key in node.attrib:props[key]=node.get(key)
        if "required" in node.attrib:props["required"]=node.get("required")=="true"
        if kind=="Label" and node.get("labelFor"):props["labelFor"]=ident(source_ids[node.get("labelFor")])
        if kind=="CheckBox":props["selected"]=False
        if kind in ("Input","TextArea","DatePicker"):props["value"]=""
        return [{"id":ident(node),"kind":kind,"props":props,"children":[x for child in node for x in controls(child)]}]
    return {"format":"ngep-ui5-preview-v1","pages":[{"id":ident(p),"title":title,"nodes":[x for child in children for x in controls(child)]} for p,children,title in pages]}
