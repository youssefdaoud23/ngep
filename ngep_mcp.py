"""Run locally with Claude Code, Codex or another stdio MCP host. No shell tools."""
import json,os,re,ssl,stat
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,ProxyHandler,HTTPSHandler,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def configuration():
    base=os.environ.get("NGEP_AGENT_URL","").rstrip("/")
    p=urlsplit(base)
    if not p.hostname or p.username is not None or p.password is not None or p.path or p.query or p.fragment or (p.scheme!="https" and not (p.scheme=="http" and p.hostname=="127.0.0.1")):raise RuntimeError("Use a direct HTTPS NGEP origin (or local 127.0.0.1 development origin)")
    file=Path(os.environ["NGEP_AGENT_TOKEN_FILE"])
    with file.open("r",encoding="ascii") as handle:
        info=os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or os.name=="posix" and info.st_mode&0o077:raise RuntimeError("Token file must be private (0600)")
        token=handle.read(128).strip()
    if not re.fullmatch(r"ngep_[A-Za-z0-9_-]{43}",token):raise RuntimeError("Invalid agent token file")
    return base,token,ssl.create_default_context(cafile=os.environ.get("NGEP_AGENT_CA_FILE") or None)

def call(path,body=None):
    base,token,context=configuration()
    payload=None if body is None else json.dumps(body,allow_nan=False).encode()
    if payload is not None and len(payload)>262144:raise ValueError("Proposal exceeds request limit")
    req=Request(base+"/api/agent/"+path,data=payload,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"})
    try:
        with build_opener(ProxyHandler({}),NoRedirect,HTTPSHandler(context=context)).open(req,timeout=20) as response:
            data=response.read(524289)
            if len(data)>524288:raise ValueError("Response exceeds limit")
            return json.loads(data)
    except HTTPError as e:
        status=e.code;e.close()
        raise ValueError("NGEP request rejected (HTTP "+str(status)+"). Check credential, application scope and draft revision.") from None
    except (URLError,OSError):raise ValueError("NGEP connection failed; verify server URL and trusted TLS certificate") from None

def app_id(value):
    if not re.fullmatch(r"[a-f0-9]{24}",value):raise ValueError("Invalid application ID")
    return value

mcp=FastMCP("NGEP Studio")
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False))
def list_apps()->list[dict]:
    """List only applications explicitly granted to this agent credential."""
    return call("apps")
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False))
def read_draft(application_id:str)->dict:
    """Read an assigned application draft and its optimistic revision. No records or credentials."""
    return call("apps/"+app_id(application_id)+"/draft")
@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False))
def propose_draft(application_id:str,expected_revision:int,schema:dict,summary:str,confirm:bool=False)->dict:
    """Create a pending proposal ONLY after the user approves proposal creation. A human must review it in NGEP. Cannot change integration references or publish."""
    if confirm is not True:raise ValueError("Get explicit user approval before creating a proposal")
    return call("apps/"+app_id(application_id)+"/proposal",{"expected_revision":expected_revision,"schema":schema,"summary":summary,"confirm":True})
if __name__=="__main__":
    mcp.run(transport="stdio")
