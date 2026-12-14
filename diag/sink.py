"""Localhost sink: the browser cannot hand you a file, but it can POST one here.

    python diag/sink.py            # listens on 127.0.0.1:9077, writes diag/neo_out/<name>

Only 127.0.0.1, only POST, only a plain filename (no path parts). Nothing else is accepted.
"""
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "neo_out")
os.makedirs(OUT, exist_ok=True)


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        u = urlparse(self.path)
        name = (parse_qs(u.query).get("name") or ["payload.txt"])[0]
        name = os.path.basename(name).replace("..", "_")
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        fp = os.path.join(OUT, name)
        with open(fp, "wb") as fh:
            fh.write(body)
        print(f"SAVED {fp} {len(body)} B", flush=True)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        return


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9077
    print(f"sink on http://127.0.0.1:{port} -> {OUT}", flush=True)
    HTTPServer(("127.0.0.1", port), H).serve_forever()
