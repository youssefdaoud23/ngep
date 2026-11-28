# Connecting NGEP to coding agents

Install the bridge on your workstation, not inside the coding agent's model API. The workstation must reach the direct HTTPS NGEP endpoint through your private network. Configure the server's optional TLS override first. Create an application-scoped credential in Administration; store it in a separate private file (Linux/macOS: chmod 600 ~/.config/ngep/token). Do not include token contents in configuration, source, prompts or command arguments.

Example Codex local configuration (replace paths and host):

~~~toml
[mcp_servers.ngep]
command = "/home/you/ngep/.mcp-venv/bin/python"
args = ["/home/you/ngep/ngep_mcp.py"]
[mcp_servers.ngep.env]
NGEP_AGENT_URL = "https://ngep.internal:8099"
NGEP_AGENT_TOKEN_FILE = "/home/you/.config/ngep/token"
NGEP_AGENT_CA_FILE = "/home/you/.config/ngep/ca.pem"
~~~

Example Claude Code local MCP JSON (use local configuration, not a committed repository file):

~~~json
{"mcpServers":{"ngep":{"type":"stdio","command":"/home/you/ngep/.mcp-venv/bin/python","args":["/home/you/ngep/ngep_mcp.py"],"env":{"NGEP_AGENT_URL":"https://ngep.internal:8099","NGEP_AGENT_TOKEN_FILE":"/home/you/.config/ngep/token","NGEP_AGENT_CA_FILE":"/home/you/.config/ngep/ca.pem"}}}}
~~~

Omit NGEP_AGENT_CA_FILE if the certificate already chains to a trusted system CA. On Windows use absolute paths to the venv's Scripts/python.exe and script, and secure the token file using user-only filesystem ACLs. Never use an insecure TLS setting. Local HTTP 127.0.0.1 is for direct loopback development only; Docker NAT can cause the server to see a non-loopback address.

Example workflow: ask the agent to list granted apps, read the draft of one app and propose a responsive form layout. Review the proposal in the website. Accepting replaces only the draft with a revision check; use the normal designer to preview and publish separately. Read-only credentials cannot propose. Expired/revoked credentials cannot authorize new calls or approval of their pending proposals. No automatic publishing, customer-record reads, shell, or arbitrary integration actions.

CI tests a real stdio MCP session with the official SDK. Testing with installed Claude Code and Codex on the operator's machine is a separate acceptance gate.
