"""Validated, bounded logical-record queries and relationship checks."""
import datetime,re,sqlite3,time
import psycopg

RECORD_ID=re.compile(r"[a-f0-9]{32}")
TABLE_ID=re.compile(r"[a-f0-9]{24}")
def initialize(c):
    if "schema_revision" not in {r["name"] for r in c.execute("PRAGMA table_info(data_tables)")}:c.execute("ALTER TABLE data_tables ADD COLUMN schema_revision INTEGER NOT NULL DEFAULT 1")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS record_links(source_record_id TEXT NOT NULL REFERENCES data_records(id), column_key TEXT NOT NULL, target_record_id TEXT NOT NULL REFERENCES data_records(id), PRIMARY KEY(source_record_id,column_key));
    CREATE INDEX IF NOT EXISTS record_links_target ON record_links(target_record_id);
    """)

def check_relations(c,table_id,columns,get_table):
    for col in columns:
        if col["type"]!="relation":continue
        if col["target_table"]==table_id:raise ValueError("Self-referencing columns are not supported")
        target=get_table(c,col["target_table"])
        if not target or not any(x["key"]==col["target_label"] and x["type"] in ("text","email") for x in target["columns"]):raise ValueError("Select an existing target table and text/email label column")

def validate_reference(c,col,value):
    if not isinstance(value,str) or not RECORD_ID.fullmatch(value):raise ValueError("Invalid related record ID")
    if not c.execute("SELECT 1 FROM data_records WHERE id=? AND table_id=? AND archived=0",(value,col["target_table"])).fetchone():raise ValueError("Related record is missing, archived or belongs to another table")

def sync_links(c,table,record_id,values):
    c.execute("DELETE FROM record_links WHERE source_record_id=?",(record_id,))
    for col in table["columns"]:
        if col["type"]=="relation" and values.get(col["key"]) is not None:
            c.execute("INSERT INTO record_links VALUES(?,?,?)",(record_id,col["key"],values[col["key"]]))

def incoming(c,record_id):
    return c.execute("SELECT 1 FROM record_links l JOIN data_records r ON r.id=l.source_record_id WHERE l.target_record_id=? AND r.archived=0 LIMIT 1",(record_id,)).fetchone() is not None

def query(c,table,body,record_info):
    filters=body.get("filters",[]);sort=body.get("sort");offset=body.get("offset",0)
    if not isinstance(filters,list) or len(filters)>5 or type(offset) is not int or not 0<=offset<=100000:raise ValueError("Use at most five filters and a valid record offset")
    columns={col["key"]:col for col in table["columns"]}
    pg=getattr(c,"dialect",None)=="postgres"
    def expr(key):
        col=columns.get(key) if isinstance(key,str) else None
        if not col:raise ValueError("Unknown query column")
        sql="(values_json::jsonb ->> CAST(? AS TEXT))" if pg else "json_extract(values_json,?)"
        if col["type"]=="number":sql="CAST("+sql+" AS "+("DOUBLE PRECISION" if pg else "REAL")+")"
        return col,sql,key if pg else "$."+key
    clauses=["table_id=?","archived=0"];args=[table["id"]]
    for item in filters:
        if not isinstance(item,dict):raise ValueError("Invalid filter")
        col,sql,key=expr(item.get("column"));op=item.get("operator")
        if op in ("empty","not_empty"):
            clauses.append(sql+(" IS NULL" if op=="empty" else " IS NOT NULL"));args.append(key);continue
        if op not in ("eq","ne","contains","gt","gte","lt","lte"):raise ValueError("Unknown filter operator")
        kind=col["type"];value=item.get("value")
        if op=="contains" and kind not in ("text","email"):raise ValueError("Contains requires a text/email column")
        if op in ("gt","gte","lt","lte") and kind not in ("number","date"):raise ValueError("Ordered comparison requires number/date")
        if kind=="number":
            if type(value) not in (int,float) or not -1e15<=value<=1e15:raise ValueError("Invalid numeric filter")
        elif kind=="boolean":
            if type(value) is not bool:raise ValueError("Invalid boolean filter")
            value=("true" if value else "false") if pg else int(value)
        else:
            if not isinstance(value,str) or len(value)>500 or "\x00" in value:raise ValueError("Invalid text filter")
            if kind=="date":
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):raise ValueError("Invalid date filter")
                datetime.date.fromisoformat(value)
            if kind=="relation" and not RECORD_ID.fullmatch(value):raise ValueError("Invalid related record filter")
        if op=="contains":clauses.append(("strpos(" if pg else "instr(")+sql+",?)>0")
        else:clauses.append(sql+" "+{"eq":"=","ne":"<>","gt":">","gte":">=","lt":"<","lte":"<="}[op]+" ?")
        args.extend((key,value))
    ordering="created DESC,id DESC"
    if sort is not None:
        if not isinstance(sort,dict) or sort.get("direction") not in ("asc","desc"):raise ValueError("Invalid sort")
        _,sql,key=expr(sort.get("column"));ordering=sql+" "+sort["direction"].upper()+" NULLS LAST,"+ordering;args.append(key)
    args.append(offset)
    statement="SELECT * FROM data_records WHERE "+" AND ".join(clauses)+" ORDER BY "+ordering+" LIMIT 51 OFFSET ?"
    deadline=time.monotonic()+3
    if pg:c.raw.execute("SET statement_timeout TO '3s'")
    else:c.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
    try:rows=c.execute(statement,args).fetchall()
    except (sqlite3.OperationalError,psycopg.Error):raise ValueError("Record query failed or exceeded its time limit") from None
    finally:
        if pg:c.raw.execute("SET statement_timeout TO '15s'")
        else:c.set_progress_handler(None,0)
    return {"records":[record_info(r) for r in rows[:50]],"has_more":len(rows)>50,"offset":offset}


def published_projection(table,result,node):
    # The server pins columns when publishing; request parameters cannot
    # expand them. Legacy snapshots see only original columns.
    pinned=node.get("visible_columns")
    if isinstance(pinned,list):
        allowed={key for key in pinned if isinstance(key,str)}
    else:
        allowed={col["key"] for col in table["columns"] if col.get("introduced_revision",1)==1}
    columns=[{k:v for k,v in col.items() if k not in ("target_table","target_label","introduced_revision")} for col in table["columns"] if col["key"] in allowed]
    keys={col["key"] for col in columns}
    records=[{**row,"values":{key:value for key,value in row["values"].items() if key in keys}} for row in result["records"]]
    return {"table":{**table,"columns":columns},"result":{**result,"records":records}}
