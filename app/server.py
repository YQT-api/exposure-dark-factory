"""Placeholder service for the Dark Factory skeleton.

Standard library only: builds and runs with no network access.
Replaced by the real service after kickoff.
"""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer


def health():
    return {"status": "ok", "service": "dark-factory-placeholder"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/healthz", "/"):
            body = json.dumps(health()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def main():
    port = int(os.environ.get("PORT", "8080"))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
