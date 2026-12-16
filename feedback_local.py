"""Local, manual testing only. Serve published assets and atomic anonymous counters on loopback."""
import json
import os
import sqlite3
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, HTTPServer
from pathlib import Path

from config import JST
from reader_feedback import vote

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
HOST = "127.0.0.1"
PORT = 8795


class Preview(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(DOCS))

    def log_message(self, *args):
        pass

    def do_POST(self):
        if (self.headers.get("Host") != f"{HOST}:{PORT}" or self.path != "/votes"
                or self.headers.get("Origin") != f"http://{HOST}:{PORT}"
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 128:
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            valid = vote(self.server.counts, DOCS, datetime.now(JST).date(), body)
        except (ValueError, sqlite3.Error):
            valid = False
        self.send_response(204 if valid else 400)
        self.end_headers()


def serve():
    # Explicitly opt into a private .db file outside the published site for local reporting.
    path = os.environ.get("NEWS_FEEDBACK_DB") or ":memory:"
    if path != ":memory:" and (Path(path).resolve().is_relative_to(ROOT) or Path(path).suffix != ".db"):
        raise ValueError("Save the private .db outside the repository")
    with HTTPServer((HOST, PORT), Preview) as server:
        server.counts = sqlite3.connect(path)
        try:
            server.serve_forever()
        finally:
            server.counts.close()


if __name__ == "__main__":
    serve()
