"""Bounded, server-defined aggregate queries over logical tables."""
import re,sqlite3,time
import psycopg
AGGREGATES={"count","sum","avg","min","max"}
KEY=re.compile(r"[a-z][a-z0-9_]{0,39}")
def spec(body,kind):
    if kind not in ("live_metric","bar_chart"):raise ValueError("Invalid analytics type")
    aggregation=body.get("aggregation","count")
    if not isinstance(aggregation,str) or aggregation not in AGGREGATES or kind=="bar_chart" and aggregation not in ("count","sum"):raise ValueError("Invalid aggregate")
    out={"aggregation":aggregation}
    for name in ("value_column","group_by"):
        value=body.get(name,"")
        if not isinstance(value,str) or (value and not KEY.fullmatch(value)):raise ValueError("Invalid analytics column")
        out[name]=value
    return out
def validate(table,kind,body,publishing=True):
    q=spec(body,kind)
    columns={c["key"]:c for c in table["columns"]}
    if q["aggregation"]!="count":
        if not q["value_column"] and not publishing:return q
        if columns.get(q["value_column"],{}).get("type")!="number":raise ValueError("Select a numeric aggregate column")
    if kind=="bar_chart":
        if not q["group_by"] and not publishing:return q
        if columns.get(q["group_by"],{}).get("type") not in ("text","boolean","date","email"):raise ValueError("Select a categorical grouping column")
    return q
def run(c,table,kind,body):
    q=validate(table,kind,body);agg=q["aggregation"];key=q["value_column"]
    # Only fixed SQL function names and bound JSON paths; no dynamic SQL from user input.
    pg=getattr(c,"dialect",None)=="postgres"
    extract="(values_json::jsonb ->> CAST(? AS TEXT))" if pg else "json_extract(values_json,?)"
    expr="COUNT(*)" if agg=="count" else {"sum":"SUM","avg":"AVG","min":"MIN","max":"MAX"}[agg]+"(CAST("+extract+(" AS DOUBLE PRECISION))" if pg else " AS REAL))")
    args=[] if agg=="count" else [key if pg else "$."+key]
    deadline=time.monotonic()+3
    if pg:c.raw.execute("SET statement_timeout TO '3s'")
    else:c.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
    try:
        if kind=="live_metric":
            value=c.execute("SELECT "+expr+" FROM data_records WHERE table_id=? AND archived=0",(*args,table["id"])).fetchone()[0]
            return {"kind":kind,"value":value,"aggregation":agg}
        # Place group expression first in query, then the aggregate arguments.
        rows=c.execute("SELECT "+extract+" AS category,"+expr+" AS amount FROM data_records WHERE table_id=? AND archived=0 GROUP BY category ORDER BY amount DESC NULLS LAST,category ASC NULLS FIRST LIMIT 13",(q["group_by"] if pg else "$."+q["group_by"],*args,table["id"])).fetchall()
        group_type=next(x["type"] for x in table["columns"] if x["key"]==q["group_by"])
        def label(x):
            if x is None or x=="":return "(blank)"
            if group_type=="boolean":return "Yes" if x in (True,1,"true") else "No"
            return str(x)[:120]
        return {"kind":kind,"aggregation":agg,"groups":[{"label":label(r[0]),"value":r[1]} for r in rows[:12]],"has_more":len(rows)>12}
    except (sqlite3.OperationalError,psycopg.Error):raise ValueError("Analytics query failed or exceeded its time limit") from None
    finally:
        if pg:c.raw.execute("SET statement_timeout TO '15s'")
        else:c.set_progress_handler(None,0)
