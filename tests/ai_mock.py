# CI-only fake Ollama service, never deployed by Compose.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length","0")))
        proposal={"name":"AI equipment","pages":[{"label":"Request","children":[{"type":"text","label":"Employee","required":True},{"type":"number","label":"Quantity","required":True}]}]}
        payload=json.dumps({"message":{"content":json.dumps(proposal)},"done_reason":"stop"}).encode()
        self.send_response(200);self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)
if __name__=="__main__":ThreadingHTTPServer(("127.0.0.1",8766),Handler).serve_forever()
