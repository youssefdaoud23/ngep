"""Bounded process counters and redacted operational diagnostics."""
import threading,time
START=time.monotonic()
LOCK=threading.Lock()
COUNTERS={"requests":0,"2xx":0,"3xx":0,"4xx":0,"5xx":0,"other":0,"overload":0,"audit_errors":0}
DURATION=0.0
def record(status,elapsed):
    global DURATION
    with LOCK:
        COUNTERS["requests"]+=1
        key=str(status//100)+"xx";COUNTERS[key if key in ("2xx","3xx","4xx","5xx") else "other"]+=1
        DURATION+=max(0,elapsed)
def event(key):
    if key in ("overload","audit_errors"):
        with LOCK:COUNTERS[key]+=1
def snapshot():
    with LOCK:
        return {**COUNTERS,"uptime_seconds":int(time.monotonic()-START),"mean_request_ms":round(1000*DURATION/max(1,COUNTERS["requests"]),2)}
def ready(c):
    return bool(c.execute("SELECT 1 FROM vault_meta WHERE id=1").fetchone() and c.execute("SELECT 1 FROM offline_instance WHERE id=1").fetchone())
def report(c):
    return {"database":"postgresql" if getattr(c,"dialect",None)=="postgres" else "sqlite","ready":ready(c),"process":snapshot(),"automation":{r["status"]:r["total"] for r in c.execute("SELECT status,count(*) AS total FROM automation_jobs GROUP BY status")}}
