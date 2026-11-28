#!/usr/bin/env python3
"""Copy legacy Studio installation to NGEP, including orphaned Docker containers."""
import json, os, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TARGET="ngep_ngep-data"
KEYS=("ADMIN_USER","ADMIN_PASSWORD","BIND","PORT","SECURE_COOKIE","ALLOWED_NETWORKS","API_ALLOWED_ORIGINS","API_TOKENS_JSON")
def docker(*args):
    return subprocess.check_output(["docker",*args],text=True).strip()
def run(*args):
    subprocess.run(["docker",*args],check=True)
def die(message):
    raise SystemExit(message)
def quote(value):
    if "\n" in value or "\r" in value or "\x00" in value:
        die("Multiline settings need manual migration; no changes made.")
    # Compose single-quoted dotenv values are literal except escaped quote.
    return "'"+value.replace("\\","\\\\").replace("'","\\'")+"'"

def main():
    os.chdir(ROOT)
    if Path(".env").exists(): die("Refusing to replace existing .env. Back it up first.")
    if TARGET in docker("volume","ls","-q").splitlines(): die("Target volume already exists; refusing to overwrite it.")
    ids=docker("ps","-aq","--filter","label=com.docker.compose.service=studio").splitlines()
    matches=[]
    for cid in ids:
        obj=json.loads(docker("inspect",cid))[0]
        mounts=[m for m in obj["Mounts"] if m.get("Destination")=="/data" and m.get("Type")=="volume" and m.get("Name","").endswith("_dxp-data")]
        if len(mounts)==1: matches.append((obj,mounts[0]["Name"]))
    if len(matches)!=1: die("Expected exactly one legacy Studio container with a named data volume; found "+str(len(matches))+". Do not remove any volumes.")
    obj,source=matches[0]
    config=dict(v.split("=",1) for v in obj["Config"]["Env"] if "=" in v)
    values={key:config["DXP_"+key] for key in KEYS if "DXP_"+key in config}
    if not values.get("ADMIN_PASSWORD"): die("Legacy admin password not found; manual migration needed.")
    # Host bind/port are Compose-side, not necessarily in Config.Env.
    ports=obj["HostConfig"].get("PortBindings",{}).get("8080/tcp",[])
    ipv4=[p for p in ports if p.get("HostIp","") in ("","0.0.0.0","127.0.0.1") or "." in p.get("HostIp","")]
    if len(ipv4)!=1: die("Cannot determine original IPv4 port binding; manual migration needed.")
    values["BIND"]=ipv4[0].get("HostIp") or "0.0.0.0"
    values["PORT"]=ipv4[0]["HostPort"]
    lines=["NGEP_"+k+"="+quote(v) for k,v in values.items()]
    for k in ("N8N_WEBHOOK_URL","N8N_WEBHOOK_TOKEN","NGEP_N8N_TARGETS_JSON"):
        if k in config: lines.append(k+"="+quote(config[k]))
    content="\n".join(lines)+"\n"
    # Validate env interpolation in a temporary file before touching the container.
    temp=ROOT/".env.migration"
    if temp.exists(): die("Temporary .env.migration exists; inspect it first.")
    fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,"w") as f:f.write(content)
        parsed=json.loads(docker("compose","--env-file",str(temp),"config","--format","json"))
        env=parsed["services"]["studio"]["environment"]
        for k,v in values.items():
            if k not in ("BIND","PORT") and env.get("NGEP_"+k)!=v: die("Setting did not round-trip; manual migration required.")
        for k in ("N8N_WEBHOOK_URL","N8N_WEBHOOK_TOKEN","NGEP_N8N_TARGETS_JSON"):
            if k in config and env.get(k)!=config[k]: die("Integration setting did not round-trip; manual migration required.")
        if parsed["volumes"]["ngep-data"]["name"]!=TARGET: die("Unexpected Compose project or volume override.")
        # No destructive changes: old container and original volume stay intact.
        if obj["State"]["Running"]: run("stop",obj["Id"])
        run("volume","create","--label","com.docker.compose.project=ngep","--label","com.docker.compose.volume=ngep-data",TARGET)
        image=obj["Image"]
        run("run","--rm","--network","none","--user","0","--entrypoint","sh","-v",source+":/old:ro","-v",TARGET+":/new",image,"-ec","test -f /old/studio.db; test -z \"$(ls -A /new)\"; cp -a /old/. /new/; test -s /new/studio.db")
        run("run","--rm","--network","none","--entrypoint","python","-v",TARGET+":/data:ro",image,"-c","import sqlite3; c=sqlite3.connect('file:/data/studio.db?mode=ro',uri=True); assert c.execute('PRAGMA quick_check').fetchone()[0]=='ok'; print('Database integrity PASS')")
        os.replace(temp,ROOT/".env")
    finally:
        if temp.exists():temp.unlink()
    print("Migration complete. Old container is stopped; original data volume retained.")
    print("Run: docker compose up -d --build")
if __name__=="__main__": main()
