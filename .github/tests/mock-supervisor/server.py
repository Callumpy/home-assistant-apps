#!/usr/bin/env python3
"""A stand-in for the Home Assistant Supervisor API, for starting apps in CI.

  server.py <routes.json>

routes.json maps "METHOD /path" to the `data` to answer with; anything else
gets an empty object. Answers use the Supervisor's envelope
({"result": "ok", "data": ...}), which is all bashio needs. Every request is
logged, so a failing test shows what the app asked for.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

with open(sys.argv[1], encoding="utf-8") as routes_file:
    ROUTES = json.load(routes_file)


class Handler(BaseHTTPRequestHandler):
    def _answer(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        path = self.path.split("?", 1)[0]
        data = ROUTES.get(f"{self.command} {path}", {})
        body = json.dumps({"result": "ok", "data": data}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = _answer

    def log_message(self, fmt: str, *args) -> None:
        print(f"supervisor: {self.command} {self.path}", flush=True)


ThreadingHTTPServer(("0.0.0.0", 80), Handler).serve_forever()
