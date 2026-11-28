"""Independent synthetic samples; explicit creation only, no external effects."""
import json
import secrets
import workflow_store

CATALOG=[
    {"id":"purchase-request","name":"Purchase request","kind":"application",
     "description":"Two-page request form with conditional justification and server-side validation.",
     "features":["Multi-page navigation","Conditional fields","Business rules","Local submissions"]},
    {"id":"inventory-dashboard","name":"Inventory dashboard","kind":"application",
     "description":"Live metrics, category chart and inventory records, with a second page to add stock.",
     "features":["Local database","Seeded synthetic data","Live analytics","Data-bound form"]},
    {"id":"approval-routing","name":"Approval routing","kind":"workflow",
     "description":"Route requests of 1,000 or more to manual review; lower amounts to automatic approval.",
     "features":["Visual decisions","Typed values","Simulation","Versioned durable runs"]},
    {"id":"incident-routing","name":"Incident routing","kind":"workflow",
     "description":"Classify critical incidents for immediate review and route other incidents to the normal queue.",
     "features":["Boolean input","Conditional branching","Trace","Execution history"]},
]


def node(ident,kind,label,**kwargs):
    return {"id":ident,"type":kind,"label":label,**kwargs}


def page(ident,label,*children):
    return {"id":ident,"label":label,"children":list(children)}


def purchase():
    return {"name":"Demo · Purchase request","schema_version":2,"workflow":False,
        "theme":{"palette":"blue","width":"wide"},
        "launchpad":{"category":"Samples","description":"Synthetic purchase request with business rules","icon":"finance"},
        "pages":[
            page("request","Request details",
                node("intro","callout","Purchase request",tone="info",content="Try an amount below or above 1,000. Larger requests require a justification."),
                node("details","columns","Request information",children=[
                    node("requester","text","Requester",required=True,placeholder="Demo requester"),
                    node("department","select","Department",options=["IT","Operations","Finance"],required=True),
                    node("amount","number","Amount",required=True),
                    node("purpose","text","Purpose",required=True)]),
                node("justification","textarea","Justification",required=True),
                node("next","action_button","Continue",action="next")),
            page("review","Review and submit",
                node("review_info","paragraph","Review",content="Your request will be saved locally. This demo does not send an email or trigger an external workflow."),
                node("confirmed","checkbox","I confirm the request",required=True),
                node("back","action_button","Back to details",action="back"))],
        "rules":[{"effect":"show_when","target":"justification","when":{"field":"amount","op":"gte","value":1000}},
                 {"effect":"reject_when","when":{"field":"amount","op":"lte","value":0},"message":"Amount must be positive."}]}


def inventory(table):
    return {"name":"Demo · Inventory dashboard","schema_version":2,"workflow":False,
        "theme":{"palette":"forest","width":"wide"},
        "launchpad":{"category":"Samples","description":"Synthetic live inventory dashboard","icon":"inventory"},
        "pages":[page("dashboard","Overview",
            node("welcome","callout","Inventory overview",tone="info",content="These widgets query your independent demo table. Add a record on the Stock entry page to see the totals change."),
            node("metrics","columns","Inventory metrics",children=[
                node("count","live_metric","Inventory records",table_id=table,aggregation="count"),
                node("total","live_metric","Units in stock",table_id=table,aggregation="sum",value_column="quantity")]),
            node("chart","bar_chart","Stock by category",table_id=table,aggregation="sum",value_column="quantity",group_by="category"),
            node("records","data_table","Inventory records",table_id=table),
            node("add","action_button","Add stock",action="page",target_page="entry")),
            page("entry","Stock entry",
                 node("item","text","Item",required=True),
                 node("category","select","Category",required=True,options=["Hardware","Office","Safety"]),
                 node("quantity","number","Quantity",required=True),
                 node("overview","action_button","Back to overview",action="page",target_page="dashboard"))],
        "rules":[{"effect":"reject_when","when":{"field":"quantity","op":"lte","value":0},"message":"Quantity must be positive."}],
        "data_binding":{"table_id":table,"mapping":{"item":"item","category":"category","quantity":"quantity"}}}


def graph(sample):
    approval=sample=="approval-routing"
    field="amount" if approval else "critical"
    return {"format":"ngep-workflow-v1","name":"Demo · "+("Approval routing" if approval else "Incident routing"),"entry":"start","nodes":[
        {"id":"start","type":"start","next":"decision"},
        {"id":"decision","type":"branch","left":{"field":field},"op":"gte" if approval else "eq","right":{"literal":1000 if approval else True},"yes":"review","no":"standard"},
        {"id":"review","type":"assign","key":"route","value":{"literal":"manual review" if approval else "immediate review"},"next":"finish"},
        {"id":"standard","type":"assign","key":"route","value":{"literal":"automatic approval" if approval else "normal queue"},"next":"finish"},
        {"id":"finish","type":"finish","output":["route"]}]}


def create(c,sample,validate_schema,validate_table,get_table,validate_record,check_bindings):
    if not isinstance(sample,str) or sample not in {r["id"] for r in CATALOG}:raise ValueError("Unknown sample")
    c.execute("BEGIN IMMEDIATE")
    if sample in ("approval-routing","incident-routing"):
        w=workflow_store.create(c,graph(sample))
        return {"kind":"workflow","id":w["id"],"inputs":{"amount":1200} if sample=="approval-routing" else {"critical":True}}
    table=None
    if sample=="inventory-dashboard":
        if c.execute("SELECT count(*) FROM data_tables").fetchone()[0]>=100:raise ValueError("Maximum 100 tables")
        table=secrets.token_hex(12)
        name,columns=validate_table({"name":"Demo Inventory "+table[:12],"columns":[
            {"key":"item","label":"Item","type":"text","required":True},
            {"key":"category","label":"Category","type":"text","required":True},
            {"key":"quantity","label":"Quantity","type":"number","required":True}]})
        c.execute("INSERT INTO data_tables(id,name,columns_json) VALUES(?,?,?)",(table,name,json.dumps(columns)))
        meta=get_table(c,table)
        for item,category,quantity in [("Docking station","Hardware",12),("Monitor","Hardware",18),("Notebook","Office",40),("Pens","Office",80),("Safety gloves","Safety",25),("Safety glasses","Safety",15)]:
            values=validate_record(meta,{"item":item,"category":category,"quantity":quantity},c)
            c.execute("INSERT INTO data_records(id,table_id,values_json) VALUES(?,?,?)",(secrets.token_hex(16),table,json.dumps(values)))
    schema=validate_schema(inventory(table) if table else purchase())
    check_bindings(c,schema,publishing=True)
    # Save only a draft. Explicit normal publication and access grants apply.
    ident=secrets.token_hex(12)
    c.execute("INSERT INTO apps(id,name,draft) VALUES(?,?,?)",(ident,schema["name"],json.dumps(schema)))
    return {"kind":"application","id":ident,**({"table_id":table} if table else {})}
