"""Harbour Trace: local-only service and self-contained demo builder."""
from __future__ import annotations

import argparse
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import trace_index
import draft_model
from verify import verify

HERE = Path(__file__).resolve().parent


def read(file):
    return (HERE / file).read_text(encoding="utf-8")


def page(model="", live=False):
    data = trace_index.build()
    for s in data["snapshots"]:
        point = trace_index.build(cutoff=s["as_of"])
        s.update(stats=point["stats"], issues=point["issues"])
    data.update(live=live, model=model, note=read("analyst-note.txt").strip(), recording=None)
    data["stale"] = json.loads(read("recording-stale.json"))
    rec = HERE / "recording.json"
    if rec.is_file():
        sample = json.loads(read("recording.json"))
        if sample["note"] == data["note"]:
            data["recording"] = sample
    payload = json.dumps(data, ensure_ascii=True).replace("<", r"\u003c")
    return (read("index.template.html").replace("/*STYLE*/", read("style.css"))
            .replace("/*SCRIPT*/", read("app.js")).replace("/*DATA*/", payload))


def strict_load(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return result

    def reject(_):
        raise ValueError("Invalid number")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject)


class Service(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0, model="", model_port=11434):
        self.model, self.model_port = model, model_port
        self.busy = threading.Lock()
        self.html = page(model, live=True).encode("utf-8")
        super().__init__(("127.0.0.1", port), Handler)
        self.host = "127.0.0.1:" + str(self.server_port)
        self.url = "http://" + self.host


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, *args):
        pass

    def reply(self, status, value):
        html = isinstance(value, bytes)
        raw = value if html else json.dumps(value, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def trusted(self):
        return (self.headers.get("Host") == self.server.host and
                self.headers.get("Origin", self.server.url) == self.server.url and
                self.headers.get("Sec-Fetch-Site") not in ("cross-site", "same-site"))

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "Local requests only"})
        route = urlsplit(self.path)
        if route.path == "/":
            return self.reply(200, self.server.html)
        if route.path == "/api/snapshot":
            try:
                params = parse_qs(route.query, strict_parsing=True, max_num_fields=1)
                point = trace_index.build(cutoff=params["as_of"][0])
                return self.reply(200, point)
            except (KeyError, ValueError):
                return self.reply(400, {"error": "Use ?as_of=YYYY-MM-DDTHH:MM:SSZ"})
        return self.reply(404, {"error": "Unknown endpoint"})

    def do_POST(self):
        if not self.trusted():
            return self.reply(403, {"error": "Local requests only"})
        if self.path not in ("/api/verify", "/api/extract"):
            return self.reply(404, {"error": "Unknown endpoint"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Send application/json"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 65536:
                return self.reply(413, {"error": "Body must be 1 to 65536 bytes"})
            body = strict_load(self.rfile.read(n).decode("utf-8"))
            if type(body) is not dict or type(body.get("as_of")) is not str:
                raise ValueError
            ref = trace_index.get_snapshot(body["as_of"])
        except (ValueError, RecursionError, OSError):
            return self.reply(400, {"error": "Check JSON fields and UTC cutoff"})
        if self.path == "/api/verify":
            return self.reply(200, verify(ref, body.get("draft")))
        if ref["status"] != "PASS":
            return self.reply(409, {"error": "Snapshot is blocked"})
        if not self.server.model:
            return self.reply(409, {"error": "Start the server with --model first"})
        if not self.server.busy.acquire(False):
            return self.reply(429, {"error": "Another extraction is running"})
        try:
            draft = draft_model.generate_from_note(body.get("note"), self.server.model,
                                                   self.server.model_port)
            return self.reply(200, {"draft": draft, "verification": verify(ref, draft)})
        except ValueError as exc:
            return self.reply(422, {"error": str(exc)})
        finally:
            self.server.busy.release()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--export", type=Path, help="Build a single offline HTML file")
    p.add_argument("--port", type=int, default=0, help="Local web port, default auto")
    p.add_argument("--model", default="", help="Optional local chat model name")
    p.add_argument("--model-port", type=int, default=11434)
    p.add_argument("--open", action="store_true", help="Open in default browser")
    args = p.parse_args()
    if args.export:
        if args.export.suffix.lower() != ".html" or args.export.resolve() == HERE / "index.template.html":
            p.error("Use a new .html export path")
        args.export.write_text(page(), encoding="utf-8")
        return
    with Service(args.port, args.model, args.model_port) as service:
        print(f"Harbour Trace  {service.url}   [Ctrl+C to stop]", flush=True)
        if args.open:
            webbrowser.open(service.url)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
