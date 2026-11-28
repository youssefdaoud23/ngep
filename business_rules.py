"""Deterministic, bounded, declarative form logic. No executable expressions."""
import math
ACTIONS={"show_when","hide_when","require_when","reject_when","workflow_when"}
OPERATORS={"eq","ne","gt","gte","lt","lte","contains","empty","not_empty"}
def validate(raw,fields):
    if not isinstance(raw,list) or len(raw)>50:raise ValueError("Business rules must be an array of at most 50 rules")
    result=[];visibility=set();sources=set();required=set();workflow=False
    for r in raw:
        if not isinstance(r,dict) or not isinstance(r.get("effect"),str) or r["effect"] not in ACTIONS:raise ValueError("Invalid business rule action")
        effect=r["effect"];when=r.get("when")
        if not isinstance(when,dict) or not isinstance(when.get("field"),str) or when["field"] not in fields:raise ValueError("Select a valid rule source field")
        source=when["field"];kind=fields[source]["type"];op=when.get("op")
        if not isinstance(op,str) or op not in OPERATORS:raise ValueError("Invalid rule condition")
        sources.add(source);condition={"field":source,"op":op}
        if op in ("gt","gte","lt","lte") and kind!="number":raise ValueError("Numeric comparison requires a number field")
        if op=="contains" and kind in ("number","checkbox","switch"):raise ValueError("Contains requires a text field")
        if op not in ("empty","not_empty"):
            value=when.get("value")
            if kind in ("checkbox","switch"):
                if type(value) is not bool:raise ValueError("Rule comparison must be true or false")
            elif kind=="number":
                if type(value) not in (int,float) or not -1e15<=value<=1e15:raise ValueError("Invalid numeric rule comparison")
            else:
                if not isinstance(value,str) or len(value)>500:raise ValueError("Invalid text rule comparison")
                if kind in ("select","radio") and op in ("eq","ne") and value not in fields[source]["options"] and value!="":raise ValueError("Rule comparison is not a valid option")
            condition["value"]=value
        entry={"effect":effect,"when":condition}
        if effect in ("show_when","hide_when","require_when"):
            target=r.get("target")
            if not isinstance(target,str) or target not in fields:raise ValueError("Select a valid rule target field")
            if effect=="require_when":
                if target in required:raise ValueError("Only one conditional-required rule per field")
                required.add(target)
            else:
                if target in visibility:raise ValueError("Only one visibility rule per field")
                visibility.add(target)
            entry["target"]=target
        elif effect=="reject_when":
            message=r.get("message")
            if not isinstance(message,str) or not message.strip() or len(message)>300:raise ValueError("Enter a validation message")
            entry["message"]=message.strip()
        else:
            if workflow:raise ValueError("Only one workflow condition is allowed")
            workflow=True
        result.append(entry)
    if sources&visibility:raise ValueError("Rule source fields must always be visible; avoid chained or cyclic visibility")
    return result
def matches(condition,values):
    value=values.get(condition["field"]);op=condition["op"];other=condition.get("value")
    empty=value is None or isinstance(value,str) and not value.strip()
    if op=="empty":return empty
    if op=="not_empty":return not empty
    if op=="eq":return value==other and (type(value)==type(other) or type(value) in (int,float) and type(other) in (int,float))
    if op=="ne":return not matches({**condition,"op":"eq"},values)
    if op=="contains":return isinstance(value,str) and isinstance(other,str) and other in value
    if type(value) not in (int,float) or type(other) not in (int,float):return False
    return {"gt":lambda:value>other,"gte":lambda:value>=other,"lt":lambda:value<other,"lte":lambda:value<=other}[op]()
def evaluate(rules,values):
    hidden=set();required=set();errors=[];workflow=True
    for rule in rules:
        yes=matches(rule["when"],values);effect=rule["effect"]
        if effect=="show_when" and not yes or effect=="hide_when" and yes:hidden.add(rule["target"])
        if effect=="require_when" and yes:required.add(rule["target"])
        if effect=="reject_when" and yes:errors.append(rule["message"])
        if effect=="workflow_when":workflow=yes
    return {"hidden":hidden,"required":required,"errors":errors,"workflow":workflow}
